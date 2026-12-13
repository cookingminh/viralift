/**
 * ViraLift feedback receiver (Google Apps Script web app).
 *
 * The app's Feedback dialog posts here. Each report:
 *   - is emailed to the script owner, with its images attached;
 *   - is logged as a row in the "ViraLift feedback" Google Sheet;
 *   - has its images saved in the "ViraLift feedback" Drive folder.
 *
 * Setup: see feedback/README.md. The script runs as its owner, so the
 * sheet, the folder and the email all belong to that Google account.
 */

// Must match FEEDBACK_KEY in web/feedback.py. Not a secret (it ships inside
// the app): it only keeps stray requests out.
var APP_KEY = "vlfb_hykP3ueCtb9HgED9lbEkdmij";

// Email the reports here. Empty: the Google account that owns the script.
var NOTIFY_EMAIL = "";

var MAX_PER_DAY = 100;          // reports accepted per day
var MAX_IMAGES = 4;
var MAX_IMAGE_BYTES = 4 * 1024 * 1024;
var MAX_MESSAGE = 5000;
var TYPES = { bug: "Bug", alias: "Alias request", idea: "Idea" };

function doPost(e) {
  try {
    var body = JSON.parse((e && e.postData && e.postData.contents) || "{}");
    if (body.key !== APP_KEY) return reply_({ ok: false, error: "Not accepted." });
    if (!underDailyLimit_()) return reply_({ ok: false, error: "Too many reports today. Try again tomorrow." });

    var type = TYPES[body.type] || "Feedback";
    var message = String(body.message || "").slice(0, MAX_MESSAGE).trim();
    if (!message) return reply_({ ok: false, error: "The message is empty." });
    var from = String(body.email || "").slice(0, 200).trim();
    var app = body.app || {};
    var id = Utilities.formatDate(new Date(), "UTC", "yyyyMMdd-HHmmss") + "-" + Math.floor(Math.random() * 1000);

    var blobs = [];
    var images = (body.images || []).slice(0, MAX_IMAGES);
    for (var i = 0; i < images.length; i++) {
      var img = images[i] || {};
      var match = /^data:(image\/(png|jpeg|webp));base64,(.+)$/.exec(String(img.data || ""));
      if (!match) continue;
      var bytes = Utilities.base64Decode(match[3]);
      if (bytes.length > MAX_IMAGE_BYTES) continue;
      var ext = match[2] === "jpeg" ? "jpg" : match[2];
      blobs.push(Utilities.newBlob(bytes, match[1], id + "-" + (i + 1) + "." + ext));
    }
    if (body.log) blobs.push(Utilities.newBlob(String(body.log).slice(0, 200000), "text/plain", id + "-viralift.log"));

    var folder = folder_();
    var links = blobs.map(function (blob) { return folder.createFile(blob).getUrl(); });

    sheet_().appendRow([
      new Date(), id, type, message, from,
      app.version || "", app.os || "", app.desktop ? "desktop" : "web", app.page || "",
      links.join("\n"),
    ]);

    var subject = "[ViraLift " + type + "] " + message.split("\n")[0].slice(0, 80);
    var text = [
      message, "",
      "— " + (from || "no reply address"),
      "ViraLift " + (app.version || "?") + " · " + (app.desktop ? "desktop" : "web") + " · " + (app.os || "?"),
      "Page: " + (app.page || "?"),
      "Report " + id,
    ].join("\n");
    var options = { attachments: blobs, name: "ViraLift feedback" };
    if (from && /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(from)) options.replyTo = from;
    MailApp.sendEmail(NOTIFY_EMAIL || Session.getEffectiveUser().getEmail(), subject, text, options);

    return reply_({ ok: true, id: id });
  } catch (err) {
    return reply_({ ok: false, error: "The feedback service failed: " + err });
  }
}

/** Open the web app URL in a browser to check the deployment. */
function doGet() {
  return reply_({ ok: true, service: "ViraLift feedback" });
}

function reply_(data) {
  return ContentService.createTextOutput(JSON.stringify(data)).setMimeType(ContentService.MimeType.JSON);
}

function underDailyLimit_() {
  var props = PropertiesService.getScriptProperties();
  var today = Utilities.formatDate(new Date(), "UTC", "yyyy-MM-dd");
  var count = props.getProperty("day") === today ? Number(props.getProperty("count") || 0) : 0;
  if (count >= MAX_PER_DAY) return false;
  props.setProperties({ day: today, count: String(count + 1) });
  return true;
}

function folder_() {
  var props = PropertiesService.getScriptProperties();
  var id = props.getProperty("folderId");
  if (id) {
    try { return DriveApp.getFolderById(id); } catch (err) { /* deleted: make a new one */ }
  }
  var folder = DriveApp.createFolder("ViraLift feedback");
  props.setProperty("folderId", folder.getId());
  return folder;
}

function sheet_() {
  var props = PropertiesService.getScriptProperties();
  var id = props.getProperty("sheetId");
  if (id) {
    try { return SpreadsheetApp.openById(id).getSheets()[0]; } catch (err) { /* deleted: make a new one */ }
  }
  var book = SpreadsheetApp.create("ViraLift feedback");
  var sheet = book.getSheets()[0];
  sheet.appendRow(["Received", "Report", "Type", "Message", "Reply to", "Version", "OS", "App", "Page", "Files"]);
  sheet.setFrozenRows(1);
  props.setProperty("sheetId", book.getId());
  return sheet;
}

/** Run once from the editor (▶ setup) to grant permissions and create the
 * sheet and folder before deploying. */
function setup() {
  folder_();
  sheet_();
  Logger.log("Sheet and folder ready. Reports go to " + (NOTIFY_EMAIL || Session.getEffectiveUser().getEmail()));
}
