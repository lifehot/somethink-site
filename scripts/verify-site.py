"""Check the public Pages tree before publishing. Run with Python 3."""

import json
import os
import re
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = "somethink.space"
HOME = f"https://{DOMAIN}/"
EXCLUDE = {".git", "scripts/verify-site.py", ".github/workflows/verify-site.yml"}
FIRST_EDITION = "2027-01-01"
DATE = r"\d{4}-\d{2}-\d{2}"
RASTER_MAGIC = {
    ".jpg": b"\xff\xd8\xff",
    ".jpeg": b"\xff\xd8\xff",
    ".png": b"\x89PNG\r\n\x1a\n",
    ".webp": b"RIFF",
}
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


def media_error(path, relative):
    match = re.fullmatch(rf"media/({DATE})/[^/\\?#%]+", relative)
    if not match or path.is_symlink() or not path.is_file():
        return "invalid media path"
    day = match.group(1)
    try:
        date.fromisoformat(day)
    except ValueError:
        return "invalid media date"
    if day < FIRST_EDITION:
        return "pre-launch media date"
    suffix = path.suffix.lower()
    if suffix not in RASTER_MAGIC:
        return "unsupported media extension"
    with path.open("rb") as image:
        header = image.read(12)
    if not header.startswith(RASTER_MAGIC[suffix]) or (suffix == ".webp" and header[8:12] != b"WEBP"):
        return "invalid raster signature"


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
        self.in_issues = False
        self.issue_scripts = []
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
        if tag == "script" and attr.get("id") == "issues":
            self.in_issues = True
            self.issue_scripts.append("")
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
        if self.in_issues:
            self.issue_scripts[-1] += data
        if self.in_title and data.strip():
            if self.in_head:
                self.missing.discard("title")
            if before_launch(data):
                self.prelaunch = True

    def handle_endtag(self, tag):
        if tag == "script":
            self.in_issues = False
        if tag == "title":
            self.in_title = False
        if tag == "head":
            self.in_head = False

    def creative_images(self):
        if len(self.issue_scripts) != 1:
            raise ValueError("expected one #issues script")
        issues = json.loads(self.issue_scripts[0])
        if not isinstance(issues, list):
            raise ValueError("expected an array of issues")
        images = set()
        for issue in issues:
            if not isinstance(issue, dict) or not isinstance(issue.get("stories"), list):
                raise ValueError("expected an array of stories")
            for story in issue["stories"]:
                if not isinstance(story, dict):
                    raise ValueError("invalid story")
                creative = story.get("creative")
                if creative is None:
                    continue
                if not isinstance(creative, dict):
                    raise ValueError("invalid creative")
                if "image" in creative:
                    if not isinstance(creative["image"], str):
                        raise ValueError("invalid creative image")
                    images.add(creative["image"])
        return images


errors = []
cname = ROOT / "CNAME"
if not cname.is_file() or cname.read_text(encoding="utf-8").strip() != DOMAIN:
    errors.append(f"CNAME must contain only {DOMAIN}")
if not (ROOT / ".nojekyll").is_file():
    errors.append("Missing .nojekyll")

metadata = Metadata()
media = set()
page_images = {}
for directory, dirs, files in os.walk(ROOT):
    if ".git" in dirs:
        dirs.remove(".git")
    for name in files:
        path = Path(directory) / name
        relative = path.relative_to(ROOT).as_posix()
        if relative in EXCLUDE:
            continue
        if relative.startswith("media/"):
            reason = media_error(path, relative)
            if reason:
                errors.append(f"{relative}: {reason}")
            else:
                media.add(relative)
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
            if relative == "index.html" or (path.parent == ROOT / "editions" and suffix == ".html"):
                try:
                    page_images[relative] = page.creative_images()
                except ValueError:
                    errors.append(f"{relative}: missing or invalid #issues JSON")
        elif relative == "editions/manifest.json":
            try:
                manifest = json.loads(text)
            except json.JSONDecodeError:
                errors.append(f"{relative}: invalid JSON")
                continue
            prelaunch = prelaunch or prelaunch_manifest(manifest)
        if prelaunch:
            errors.append(f"{relative}: pre-launch edition date")

# Match the exact browser-relative paths of files verified above, regardless of walk order.
archive_media = {f"../{name}" for name in media}
for relative, images in page_images.items():
    available = media if relative == "index.html" else archive_media
    if not images <= available:
        errors.append(f"{relative}: missing or invalid creative image in #issues")

for field in sorted(metadata.missing):
    errors.append(f"index.html: missing or invalid {field}")
if errors:
    raise SystemExit("\n".join(errors))
print("Site verification passed.")
