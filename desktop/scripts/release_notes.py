"""Release notes for the desktop release (.github/workflows/desktop.yml).

    release_notes.py body          GitHub output `body`: What's new + the template
    release_notes.py latest FILE   set FILE's (latest.json) notes to plain text

desktop/WHATS_NEW.md lists the changes in the release being built, one
"- " line each; rewrite it before every release. The release page gets it as
Markdown above desktop/release-template.md. Installed apps show latest.json's
notes in a native dialog, which cannot render Markdown, so those get the same
list as plain text and nothing else.
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent


def items() -> list[str]:
    text = (HERE / "WHATS_NEW.md").read_text(encoding="utf-8")
    return [line[2:].strip() for line in text.splitlines() if line.startswith("- ")]


def plain(item: str) -> str:
    return re.sub(r"\*\*|`|\*", "", item)


def body() -> str:
    template = (HERE / "release-template.md").read_text(encoding="utf-8").strip()
    news = items()
    head = "### What's new\n\n" + "\n".join(f"- {i}" for i in news) + "\n\n" if news else ""
    return head + template


def main() -> None:
    if sys.argv[1:2] == ["body"]:
        print(f"body<<VIRALIFT_NOTES\n{body()}\nVIRALIFT_NOTES")
    elif sys.argv[1:2] == ["latest"] and len(sys.argv) == 3:
        path = Path(sys.argv[2])
        data = json.loads(path.read_text(encoding="utf-8"))
        news = items()
        data["notes"] = "What's new\n" + "\n".join(f"• {plain(i)}" for i in news) if news else ""
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        print(data["notes"] or "(no notes)")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
