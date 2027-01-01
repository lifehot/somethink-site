"""Check the public Pages tree before publishing. Run with Python 3."""

import json
import os
import re
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = "somethink.space"
HOME = f"https://{DOMAIN}/"
EXCLUDE = {".git", "scripts/verify-site.py", ".github/workflows/verify-site.yml"}
FIRST_EDITION = "2027-01-01"
DATE = r"\d{4}-\d{2}-\d{2}"
ARCHIVE_LINK = r"\beditions\\?/"  # JSON may escape the slash.
DATE_FIELD = r"""\b(?:editionDate|issueDate)\b["']?\s*\]?\s*[:=]\s*["'`]?\s*"""
EDITION_MARKER = rf"(?:{ARCHIVE_LINK}|{DATE_FIELD})({DATE})"
MANIFEST_IDS = {"date", "id", "path", "url", "href", "link", "file", "filename", "editiondate", "issuedate"}
MANIFEST_GROUPS = {"editions", "issues", "entries", "items", "archive", "latest"}
LEAKS = {
    "internal source count": r"\d+\s*个信源",
    "internal feed list": r'"feeds"\s*:',
    "internal selection ratio": r"10\s*选\s*1",
    "internal control": r"calibration-bar|recall-drawer|discovery-panel",
    "old branding": r"(?i:lifehot)",
    "possible secret": r"ghp_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}",
}


def before_launch(text, pattern=DATE):
    # Zero-padded ISO dates sort chronologically.
    return any(day < FIRST_EDITION for day in re.findall(pattern, text))


def prelaunch_manifest(value):
    if isinstance(value, str):
        return before_launch(value)
    if isinstance(value, list):
        return any(prelaunch_manifest(entry) for entry in value)
    if not isinstance(value, dict):
        return False

    # Descend through index containers, but ignore article and trend data inside entries.
    entry = any(key.lower() in MANIFEST_IDS for key in value)
    for key, item in value.items():
        if before_launch(key):
            return True
        group = key.lower() in MANIFEST_GROUPS or (not entry and isinstance(item, (dict, list)))
        if (group or key.lower() in MANIFEST_IDS) and prelaunch_manifest(item):
            return True
    return False


class Metadata(HTMLParser):
    def __init__(self):
        super().__init__()
        self.missing = {"title", "description", "canonical URL", "og:url"}
        self.in_head = self.in_title = False
        self.prelaunch = False

    def handle_starttag(self, tag, attrs):
        attr = {k: (v or "").strip() for k, v in attrs}
        for field in ("data-edition-date", "data-issue-date"):
            if before_launch(attr.get(field, "")):
                self.prelaunch = True
        if tag == "meta" and attr.get("property") == "og:title":
            if before_launch(attr.get("content", "")):
                self.prelaunch = True
        if tag == "title":
            self.in_title = True
        if tag == "head":
            self.in_head = True
        if not self.in_head:
            return
        if tag == "meta":
            content = attr.get("content")
            if attr.get("name") == "description" and content:
                self.missing.discard("description")
            if attr.get("property") == "og:url" and content in (HOME, HOME[:-1]):
                self.missing.discard("og:url")
        elif tag == "link" and "canonical" in attr.get("rel", "").lower().split():
            if attr.get("href") == HOME:
                self.missing.discard("canonical URL")

    def handle_data(self, data):
        if self.in_title and data.strip():
            if self.in_head:
                self.missing.discard("title")
            if before_launch(data):
                self.prelaunch = True

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if tag == "head":
            self.in_head = False


errors = []
cname = ROOT / "CNAME"
if not cname.is_file() or cname.read_text(encoding="utf-8").strip() != DOMAIN:
    errors.append(f"CNAME must contain only {DOMAIN}")
if not (ROOT / ".nojekyll").is_file():
    errors.append("Missing .nojekyll")

metadata = Metadata()
for directory, dirs, files in os.walk(ROOT):
    if ".git" in dirs:
        dirs.remove(".git")
    for name in files:
        path = Path(directory) / name
        relative = path.relative_to(ROOT).as_posix()
        if relative in EXCLUDE:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        # Report categories only, never copy a suspected secret into CI logs.
        for reason, pattern in LEAKS.items():
            if re.search(pattern, text):
                errors.append(f"{relative}: {reason}")
        if relative.startswith("editions/") and before_launch(relative):
            errors.append(f"{relative}: pre-launch edition path")
        suffix = path.suffix.lower()
        if suffix not in {".html", ".htm", ".json", ".js", ".mjs", ".cjs"}:
            continue
        # Source publication dates and trend history may precede the first issue.
        prelaunch = before_launch(text, EDITION_MARKER)
        if suffix in {".html", ".htm"}:
            page = metadata if relative == "index.html" else Metadata()
            page.feed(text)
            page.close()
            prelaunch = prelaunch or page.prelaunch
        elif relative == "editions/manifest.json":
            try:
                manifest = json.loads(text)
            except json.JSONDecodeError:
                errors.append(f"{relative}: invalid JSON")
                continue
            prelaunch = prelaunch or prelaunch_manifest(manifest)
        if prelaunch:
            errors.append(f"{relative}: pre-launch edition date")

for field in sorted(metadata.missing):
    errors.append(f"index.html: missing or invalid {field}")
if errors:
    raise SystemExit("\n".join(errors))
print("Site verification passed.")
