"""Check the public Pages tree before publishing. Run with Python 3."""

import os
import re
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = "somethink.space"
HOME = f"https://{DOMAIN}/"
EXCLUDE = {".git", "scripts/verify-site.py", ".github/workflows/verify-site.yml"}
DEMO_DATE = re.compile(r"2026-12-(?:2[4-9]|30)")
LEAKS = {
    "internal source count": r"\d+\s*个信源",
    "internal feed list": r'"feeds"\s*:',
    "internal selection ratio": r"10\s*选\s*1",
    "internal control": r"calibration-bar|recall-drawer|discovery-panel",
    "old branding": r"(?i:lifehot)",
    "possible secret": r"ghp_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}",
}


class Metadata(HTMLParser):
    def __init__(self):
        super().__init__()
        self.missing = {"title", "description", "canonical URL", "og:url"}
        self.in_head = self.in_title = False

    def handle_starttag(self, tag, attrs):
        if tag == "head":
            self.in_head = True
        if not self.in_head:
            return
        attr = {k: (v or "").strip() for k, v in attrs}
        if tag == "title":
            self.in_title = True
        elif tag == "meta":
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
            self.missing.discard("title")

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
        if relative == "index.html":
            metadata.feed(text)
            metadata.close()
        # Report categories only, never copy a suspected secret into CI logs.
        for reason, pattern in LEAKS.items():
            if re.search(pattern, text):
                errors.append(f"{relative}: {reason}")
        if relative.startswith("editions/") and DEMO_DATE.search(relative):
            errors.append(f"{relative}: pre-launch edition path")
        if path.suffix.lower() in {".html", ".htm", ".json", ".js", ".mjs", ".cjs"} and DEMO_DATE.search(text):
            errors.append(f"{relative}: pre-launch edition date")

for field in sorted(metadata.missing):
    errors.append(f"index.html: missing or invalid {field}")
if errors:
    raise SystemExit("\n".join(errors))
print("Site verification passed.")
