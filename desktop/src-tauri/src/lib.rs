//! ViraLift desktop: a native window around the local ViraLift backend.
//!
//! On start the app picks a free port, starts the bundled backend
//! (`resources/backend/viralift-server`, the FastAPI app frozen with
//! PyInstaller) with the bundled BLAST+ (`resources/blast`) first on PATH,
//! shows a splash until the backend answers, then loads the UI from it.
//! The backend exits by itself when this app goes away (it watches its stdin).
//!
//! Development: set VIRALIFT_BACKEND_URL (e.g. http://127.0.0.1:8765 from
//! `python -m web`) to use a running backend instead of the bundled one.

use std::fs::{self, OpenOptions};
use std::io::Write;
use std::net::{SocketAddr, TcpListener, TcpStream};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use tauri::webview::DownloadEvent;
use tauri::{AppHandle, Manager, RunEvent, Url, WebviewUrl, WebviewWindow, WebviewWindowBuilder};
use tauri_plugin_dialog::{DialogExt, MessageDialogButtons, MessageDialogKind};
use tauri_plugin_updater::UpdaterExt;

const STARTUP_TIMEOUT: Duration = Duration::from_secs(90);
/// The update download is tried this many times, waiting longer between tries.
const DOWNLOAD_ATTEMPTS: u32 = 3;
/// The check at launch waits a little, so a network that is still coming up
/// (Wi-Fi joining, a proxy starting) does not fail it.
const LAUNCH_CHECK_DELAY: Duration = Duration::from_secs(10);

/// The backend process, kept so it can be stopped on exit and before an update.
struct Backend(Mutex<Option<Child>>);

/// The bundled splash page: shown again while an update downloads and installs.
struct Splash(Url);

/// Written before an update installs; on the next launch the UI opens with
/// ?updated=X.Y.Z (and says so) when the running version matches it.
fn update_marker(app: &AppHandle) -> Option<PathBuf> {
    Some(app.path().app_data_dir().ok()?.join("updated-to"))
}

/// The update's release notes as plain text: the bullets under "What's new",
/// without Markdown. Nothing when there is no such section.
fn plain_notes(body: &str) -> String {
    let mut out = Vec::new();
    let mut inside = false;
    for line in body.lines() {
        let text = line.trim();
        let heading = text.trim_start_matches('#').trim().trim_end_matches(':').to_lowercase();
        if text.starts_with('#') || heading == "what's new" || heading == "what\u{2019}s new" {
            inside = heading == "what's new" || heading == "what\u{2019}s new";
            continue;
        }
        if !inside || text.is_empty() {
            continue;
        }
        let clean = text.replace("**", "").replace('`', "");
        out.push(match clean.strip_prefix("- ").or_else(|| clean.strip_prefix("• ")) {
            Some(rest) => format!("• {rest}"),
            None => clean,
        });
    }
    if out.is_empty() {
        String::new()
    } else {
        format!("What's new\n{}", out.join("\n"))
    }
}

fn show_update_progress(app: &AppHandle, payload: serde_json::Value) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.eval(&format!("window.viraliftUpdate && window.viraliftUpdate({payload})"));
    }
}

fn free_port() -> u16 {
    TcpListener::bind("127.0.0.1:0")
        .and_then(|listener| listener.local_addr())
        .map(|addr| addr.port())
        .unwrap_or(8765)
}

fn server_name() -> &'static str {
    if cfg!(windows) {
        "viralift-server.exe"
    } else {
        "viralift-server"
    }
}

/// The folder with the bundled resources: next to the binary in development,
/// the platform's resource folder once installed.
fn resource_root(app: &AppHandle) -> PathBuf {
    let installed = app.path().resource_dir().unwrap_or_default();
    if installed.join("backend").join(server_name()).exists() {
        return installed;
    }
    // `tauri dev`: desktop/build/ next to src-tauri/
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..").join("build")
}

/// An error with every cause under it. reqwest's own message is only
/// "error sending request for url (…)"; the reason (DNS, TLS, a reset
/// connection) is in its sources.
fn error_chain(error: &dyn std::error::Error) -> String {
    let mut text = error.to_string();
    let mut source = error.source();
    while let Some(cause) = source {
        let part = cause.to_string();
        if !text.contains(&part) {
            text.push_str(": ");
            text.push_str(&part);
        }
        source = cause.source();
    }
    text
}

/// The GitHub release page of an installer URL (…/releases/download/vX/file
/// → …/releases/tag/vX), for downloading it by hand.
fn release_page(url: &Url) -> String {
    let text = url.as_str();
    if let Some((base, rest)) = text.split_once("/releases/download/") {
        if let Some(tag) = rest.split('/').next() {
            return format!("{base}/releases/tag/{tag}");
        }
    }
    text.to_string()
}

fn open_url(url: &str) {
    let mut command = if cfg!(windows) {
        let mut c = Command::new("rundll32");
        c.args(["url.dll,FileProtocolHandler", url]);
        c
    } else if cfg!(target_os = "macos") {
        let mut c = Command::new("open");
        c.arg(url);
        c
    } else {
        let mut c = Command::new("xdg-open");
        c.arg(url);
        c
    };
    let _ = command.spawn();
}

fn update_log(app: &AppHandle) -> PathBuf {
    let dir = app.path().app_log_dir().unwrap_or_else(|_| std::env::temp_dir());
    let _ = fs::create_dir_all(&dir);
    dir.join("updater.log")
}

fn log_line(path: &Path, text: &str) {
    if let Ok(mut file) = OpenOptions::new().create(true).append(true).open(path) {
        let _ = writeln!(file, "{text}");
    }
}

fn start_backend(app: &AppHandle, port: u16, log: &Path) -> Result<Child, String> {
    let root = resource_root(app);
    let exe = root.join("backend").join(server_name());
    if !exe.exists() {
        return Err(format!("The ViraLift engine is missing from this installation ({}).", exe.display()));
    }
    let blast = root.join("blast");
    let mut paths: Vec<PathBuf> = Vec::new();
    if blast.exists() {
        paths.push(blast);
    }
    if let Some(current) = std::env::var_os("PATH") {
        paths.extend(std::env::split_paths(&current));
    }
    let path = std::env::join_paths(paths).map_err(|e| e.to_string())?;

    let out = OpenOptions::new().create(true).append(true).open(log).map_err(|e| e.to_string())?;
    let err = out.try_clone().map_err(|e| e.to_string())?;
    let mut command = Command::new(&exe);
    command
        .args(["--host", "127.0.0.1", "--port", &port.to_string(), "--exact-port", "--watch-stdin"])
        .env("PATH", path)
        .env("VIRALIFT_VERSION", app.package_info().version.to_string())
        .env("VIRALIFT_DESKTOP", "1")
        .env("PYTHONUNBUFFERED", "1")
        .stdin(Stdio::piped())
        .stdout(Stdio::from(out))
        .stderr(Stdio::from(err));
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        command.creation_flags(CREATE_NO_WINDOW);
    }
    command.spawn().map_err(|e| format!("Could not start the ViraLift engine: {e}"))
}

fn wait_until_up(port: u16, child: Option<&Mutex<Option<Child>>>) -> Result<(), String> {
    let addr = SocketAddr::from(([127, 0, 0, 1], port));
    let started = Instant::now();
    while started.elapsed() < STARTUP_TIMEOUT {
        if TcpStream::connect_timeout(&addr, Duration::from_millis(300)).is_ok() {
            return Ok(());
        }
        if let Some(lock) = child {
            if let Ok(mut guard) = lock.lock() {
                if let Some(process) = guard.as_mut() {
                    if let Ok(Some(status)) = process.try_wait() {
                        return Err(format!("The ViraLift engine stopped while starting ({status})."));
                    }
                }
            }
        }
        std::thread::sleep(Duration::from_millis(250));
    }
    Err("The ViraLift engine did not start in time.".into())
}

fn stop_backend(app: &AppHandle) {
    if let Some(state) = app.try_state::<Backend>() {
        if let Ok(mut guard) = state.0.lock() {
            if let Some(mut child) = guard.take() {
                let _ = child.kill();
                let _ = child.wait();
            }
        }
    }
}

fn show_error(window: &WebviewWindow, message: &str, log: &Path) {
    let payload = serde_json::json!({ "message": message, "log": log.display().to_string() });
    let _ = window.eval(&format!("window.viraliftError && window.viraliftError({payload})"));
}

/// Files the UI downloads (FASTA, TSV) go to the Downloads folder, renamed
/// `name (2).ext` rather than overwriting.
fn unique(path: PathBuf) -> PathBuf {
    if !path.exists() {
        return path;
    }
    let stem = path.file_stem().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default();
    let ext = path.extension().map(|s| format!(".{}", s.to_string_lossy())).unwrap_or_default();
    let dir = path.parent().map(Path::to_path_buf).unwrap_or_default();
    (2..1000)
        .map(|n| dir.join(format!("{stem} ({n}){ext}")))
        .find(|candidate| !candidate.exists())
        .unwrap_or(path)
}

/// The page asks for a manual update check by navigating here (Settings →
/// Check for updates). The navigation is cancelled and handled natively, so
/// the page needs no access to the Tauri API.
const UPDATE_PATH: &str = "/__desktop/check-update";
/// Settings → Files → Open folder: shows the data folder in Finder / Explorer.
const OPEN_DATA_PATH: &str = "/__desktop/open-data-folder";

/// The engine's per-user data folder (app/src/paths.py default_user_data_dir):
/// ~/Library/Application Support/ViraLift, %APPDATA%\ViraLift, ~/.local/share/viralift.
fn data_folder(app: &AppHandle) -> Option<PathBuf> {
    let base = app.path().data_dir().ok()?;
    Some(base.join(if cfg!(any(target_os = "macos", windows)) { "ViraLift" } else { "viralift" }))
}

fn open_data_folder(app: &AppHandle) {
    let Some(dir) = data_folder(app) else { return };
    let _ = fs::create_dir_all(&dir);
    let opener = if cfg!(target_os = "macos") {
        "open"
    } else if cfg!(windows) {
        "explorer"
    } else {
        "xdg-open"
    };
    let _ = Command::new(opener).arg(&dir).spawn();
}

fn info_dialog(app: &AppHandle, title: &str, message: String, kind: MessageDialogKind) {
    app.dialog().message(message).title(title).kind(kind).show(|_| {});
}

/// On launch (`manual` false) this stays silent unless there is an update;
/// from Settings it also says when the app is up to date or the check failed.
fn check_for_update(app: AppHandle, manual: bool) {
    tauri::async_runtime::spawn(async move {
        let updater = match app.updater() {
            Ok(updater) => updater,
            Err(error) => {
                if manual {
                    info_dialog(&app, "Check for updates", format!("Updates are not available in this build: {error}"), MessageDialogKind::Error);
                }
                return;
            }
        };
        let update = match updater.check().await {
            Ok(Some(update)) => update,
            Ok(None) => {
                if manual {
                    let version = app.package_info().version.to_string();
                    info_dialog(&app, "Check for updates", format!("ViraLift {version} is up to date."), MessageDialogKind::Info);
                }
                return;
            }
            Err(error) => {
                if manual {
                    info_dialog(&app, "Check for updates", format!("Could not check for updates: {error}\n\nCheck the internet connection and try again."), MessageDialogKind::Warning);
                }
                return;
            }
        };
        let notes = plain_notes(&update.body.clone().unwrap_or_default());
        let message = format!(
            "ViraLift {} is available (you have {}).{}\n\nInstall it now? ViraLift restarts when it is done. Your alias configs and references are kept.",
            update.version,
            update.current_version,
            if notes.trim().is_empty() { String::new() } else { format!("\n\n{}", notes.trim()) },
        );
        let handle = app.clone();
        app.dialog()
            .message(message)
            .title("Update available")
            .kind(MessageDialogKind::Info)
            .buttons(MessageDialogButtons::OkCancelCustom("Update now".into(), "Later".into()))
            .show(move |accepted| {
                if !accepted {
                    return;
                }
                tauri::async_runtime::spawn(async move {
                    let version = update.version.clone();
                    // Show the splash page with a progress bar while it downloads.
                    if let (Some(window), Some(splash)) = (handle.get_webview_window("main"), handle.try_state::<Splash>()) {
                        let mut url = splash.0.clone();
                        url.set_query(Some(&format!("update={version}")));
                        let _ = window.navigate(url);
                    }
                    // The engine's files are replaced: stop it first.
                    stop_backend(&handle);
                    let log = update_log(&handle);
                    log_line(&log, &format!("--- updating {} -> {version} from {}", update.current_version, update.download_url));

                    let mut bytes = None;
                    let mut last_error = String::new();
                    for attempt in 1..=DOWNLOAD_ATTEMPTS {
                        if attempt > 1 {
                            show_update_progress(&handle, serde_json::json!({ "stage": "retry", "attempt": attempt, "of": DOWNLOAD_ATTEMPTS, "version": version }));
                            let wait = Duration::from_secs(3 * u64::from(attempt - 1));
                            let _ = tauri::async_runtime::spawn_blocking(move || std::thread::sleep(wait)).await;
                        }
                        let (progress, v1) = (handle.clone(), version.clone());
                        let mut received: u64 = 0;
                        let mut shown: i64 = -1;
                        let downloaded = update
                            .download(
                                move |chunk, total| {
                                    received += chunk as u64;
                                    if let Some(total) = total.filter(|t| *t > 0) {
                                        let percent = (received.min(total) * 100 / total) as i64;
                                        if percent != shown {
                                            shown = percent;
                                            show_update_progress(&progress, serde_json::json!({ "stage": "download", "percent": percent, "version": v1 }));
                                        }
                                    }
                                },
                                || {},
                            )
                            .await;
                        match downloaded {
                            Ok(data) => {
                                log_line(&log, &format!("download {attempt}/{DOWNLOAD_ATTEMPTS}: ok, {} bytes", data.len()));
                                bytes = Some(data);
                                break;
                            }
                            Err(error) => {
                                last_error = error_chain(&error);
                                log_line(&log, &format!("download {attempt}/{DOWNLOAD_ATTEMPTS}: {last_error}"));
                            }
                        }
                    }

                    let marker = update_marker(&handle);
                    let failed = |message: String, offer_download: bool| {
                        if let Some(path) = &marker {
                            let _ = fs::remove_file(path);
                        }
                        let dialog = handle.dialog().message(message).title("Update failed").kind(MessageDialogKind::Error);
                        if offer_download {
                            let manual = dialog
                                .buttons(MessageDialogButtons::OkCancelCustom("Download manually".into(), "Close".into()))
                                .blocking_show();
                            if manual {
                                open_url(&release_page(&update.download_url));
                            }
                        } else {
                            dialog.blocking_show();
                        }
                        handle.restart();
                    };

                    let Some(bytes) = bytes else {
                        failed(
                            format!(
                                "ViraLift {version} could not be downloaded ({DOWNLOAD_ATTEMPTS} tries).\n\n{last_error}\n\nDownload the installer from the release page and run it: your alias configs and references are kept. ViraLift restarts on the current version."
                            ),
                            true,
                        );
                        return;
                    };
                    if let Some(path) = &marker {
                        if let Some(dir) = path.parent() {
                            let _ = fs::create_dir_all(dir);
                        }
                        let _ = fs::write(path, &version);
                    }
                    show_update_progress(&handle, serde_json::json!({ "stage": "install", "version": version }));
                    if let Err(error) = update.install(&bytes) {
                        let reason = error_chain(&error);
                        log_line(&log, &format!("install: {reason}"));
                        failed(format!("The update could not be installed: {reason}\n\nViraLift will restart on the current version."), false);
                        return;
                    }
                    log_line(&log, "install: ok");
                    handle.restart();
                });
            });
    });
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            // A second launch focuses the running app instead of starting another engine.
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.unminimize();
                let _ = window.set_focus();
            }
        }))
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .manage(Backend(Mutex::new(None)))
        .setup(|app| {
            let handle = app.handle().clone();
            let nav_handle = handle.clone();
            let window = WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                .title("ViraLift")
                .inner_size(1320.0, 900.0)
                .min_inner_size(960.0, 640.0)
                .center()
                // Let the page handle dropped files itself (the Drop zones read
                // them as HTML5 File objects); Tauri's own file-drop handling
                // would swallow the drop before the page sees it.
                .disable_drag_drop_handler()
                .on_navigation(move |url| {
                    let local = matches!(url.host_str(), Some("127.0.0.1") | Some("localhost"));
                    if local && url.path() == UPDATE_PATH {
                        check_for_update(nav_handle.clone(), true);
                        return false;
                    }
                    if local && url.path() == OPEN_DATA_PATH {
                        open_data_folder(&nav_handle);
                        return false;
                    }
                    true
                })
                .on_download(|webview, event| {
                    if let DownloadEvent::Requested { destination, .. } = event {
                        if let Ok(dir) = webview.app_handle().path().download_dir() {
                            let name = destination
                                .file_name()
                                .map(|n| n.to_owned())
                                .unwrap_or_else(|| "viralift-download".into());
                            *destination = unique(dir.join(name));
                        }
                    }
                    true
                })
                .build()?;
            if let Ok(url) = window.url() {
                app.manage(Splash(url));
            }

            let log_dir = handle.path().app_log_dir().unwrap_or_else(|_| std::env::temp_dir());
            let _ = fs::create_dir_all(&log_dir);
            let log = log_dir.join("backend.log");

            std::thread::spawn(move || {
                let (url, port) = match std::env::var("VIRALIFT_BACKEND_URL") {
                    Ok(url) if !url.is_empty() => {
                        let port = Url::parse(&url).ok().and_then(|u| u.port()).unwrap_or(8765);
                        (url, port)
                    }
                    _ => {
                        let port = free_port();
                        log_line(&log, &format!("--- starting ViraLift {} on port {port}", handle.package_info().version));
                        match start_backend(&handle, port, &log) {
                            Ok(child) => {
                                if let Some(state) = handle.try_state::<Backend>() {
                                    *state.0.lock().unwrap() = Some(child);
                                }
                            }
                            Err(message) => {
                                log_line(&log, &message);
                                show_error(&window, &message, &log);
                                return;
                            }
                        }
                        (format!("http://127.0.0.1:{port}/"), port)
                    }
                };
                let state = handle.try_state::<Backend>();
                match wait_until_up(port, state.as_ref().map(|s| &s.0)) {
                    Ok(()) => {
                        if let Ok(mut parsed) = Url::parse(&url) {
                            // Just updated: the UI says so.
                            if let Some(marker) = update_marker(&handle) {
                                if let Ok(version) = fs::read_to_string(&marker) {
                                    let _ = fs::remove_file(&marker);
                                    if version.trim() == handle.package_info().version.to_string() {
                                        parsed.set_query(Some(&format!("updated={}", version.trim())));
                                    }
                                }
                            }
                            let _ = window.navigate(parsed);
                        }
                        std::thread::sleep(LAUNCH_CHECK_DELAY);
                        check_for_update(handle.clone(), false);
                    }
                    Err(message) => {
                        log_line(&log, &message);
                        show_error(&window, &message, &log);
                    }
                }
            });
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building the ViraLift app");

    app.run(|handle, event| {
        if let RunEvent::Exit = event {
            stop_backend(handle);
        }
    });
}

#[cfg(test)]
mod tests {
    use super::plain_notes;

    #[test]
    fn notes_keep_only_whats_new_as_plain_text() {
        let body = "### What's new\n\n- **Setup** in `three` columns\n- Faster\n\n### Download\n\n| a | b |\n";
        assert_eq!(plain_notes(body), "What's new\n• Setup in three columns\n• Faster");
        assert_eq!(plain_notes("What's new\n• One"), "What's new\n• One");
        assert_eq!(plain_notes("### Download\n\n| a |"), "");
    }
}

#[cfg(test)]
mod update_tests {
    use super::*;

    #[test]
    fn release_page_from_installer_url() {
        let url = Url::parse("https://github.com/cookingminh/viralift/releases/download/v0.4.6/ViraLift_0.4.6_x64-setup.exe").unwrap();
        assert_eq!(release_page(&url), "https://github.com/cookingminh/viralift/releases/tag/v0.4.6");
        let other = Url::parse("https://example.org/file.exe").unwrap();
        assert_eq!(release_page(&other), "https://example.org/file.exe");
    }

    #[test]
    fn error_chain_keeps_the_cause() {
        let inner = std::io::Error::new(std::io::ErrorKind::ConnectionReset, "connection reset by peer");
        let outer = std::io::Error::new(std::io::ErrorKind::Other, inner);
        // io::Error with a custom inner error displays the inner message itself
        assert!(error_chain(&outer).contains("connection reset by peer"));
    }
}
