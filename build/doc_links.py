"""Check tracked Markdown destinations against the working tree, without network access."""

from html import unescape
from pathlib import Path, PurePosixPath
import posixpath
import re
import unicodedata
from urllib.parse import unquote, urlsplit


# driver/package_trial.py and driver/gold_hill_kit.py ship driver/NOTICE.md as
# STAGE-NOTICE.md at the package root. Map only its bundled links to sources.
_NOTICE = {
    "STAGE-NOTICE.md": "driver/NOTICE.md",
    "LICENSE": "LICENSE",
    "docs/licensing.md": "docs/licensing.md",
    "sample-data/README.md": "app/sample-data/README.md",
    "sample-data/showcases/README.md": "app/sample-data/showcases/README.md",
}

# Inline links/images and reference definitions. Allow titles, <paths with
# spaces> and one level of balanced parentheses in bare destinations.
_DEST = r'(<[^>]*>|(?:[^()\s\\]|\\.|\([^()]*\))+)'
_INLINE = re.compile(r'(?<!\\)\[([^\]\n]*)\]\(\s*' + _DEST +
                     r'''(?:\s+(?:"[^"]*"|'[^']*'|\([^)]*\)))?\s*\)''')
_REFERENCE = re.compile(r'^ {0,3}\[[^\]]+\]:\s*' + _DEST)
_LINES = re.compile(r"L(\d+)(?:-L(\d+))?")


def _slug(text):
    text = _INLINE.sub(r"\1", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"(?<!\w)(_+)(.+?)\1(?!\w)", r"\2", text)
    text = unescape(text).strip().lower().replace(" ", "-")
    return "".join(c for c in text if c in "-_" or unicodedata.category(c)[0] in "LMN")


def parse_markdown(text):
    headings, anchors, links = set(), set(), []
    fence = previous = ""
    for number, line in enumerate(text.splitlines(), 1):
        line = re.sub(r"^(?: {0,3}> ?)+", "", line)
        if fence:
            if re.fullmatch(r" {0,3}" + fence[0] + "{%d,}" % len(fence) + r"\s*", line):
                fence = ""
            continue
        if opening := re.match(r"^ {0,3}(`{3,}|~{3,})", line):
            fence = opening[1]
            previous = ""
            continue
        title = ""
        if heading := re.match(r"^ {0,3}#{1,6}\s+(.+)", line):
            title = re.sub(r"\s+#+\s*$", "", heading[1])
        elif previous and re.fullmatch(r" {0,3}(?:=+|-+)\s*", line):
            title = previous
        if title:
            base = slug = _slug(title)
            suffix = 0
            while slug in headings:
                suffix += 1
                slug = f"{base}-{suffix}"
            headings.add(slug)
        previous = "" if title else line.strip()
        # Preserve destinations when the visible label is a code span.
        prose = re.sub(r"(`+).*?\1", "code", line)
        anchors.update(re.findall(r'''<a\s+(?:id|name)=["']([^"']+)["']''', prose, re.I))
        links.extend((number, hit[2]) for hit in _INLINE.finditer(prose))
        if definition := _REFERENCE.match(prose):
            links.append((number, definition[1]))
    return headings | anchors, links


def check_links(root: Path, paths: set[str], *, files_to_check: set[str] | None = None,
                online_root: str | None = None) -> list[str]:
    """Return file:line errors for local links with exact Git path casing.

    paths contains the POSIX paths in this checkout or package. files_to_check
    restricts link sources only, so anchors in other documents still resolve.
    online_root also checks links pointing to main against this checkout.
    """
    errors = []
    folders = {str(parent) for path in paths for parent in PurePosixPath(path).parents}
    docs, lengths = {}, {}
    for path in sorted(paths):
        if path.lower().endswith((".md", ".markdown")):
            try:
                text = (root / path).read_text(encoding="utf-8-sig")
            except (OSError, UnicodeError):
                errors.append(f"{path}:1: missing or unreadable Markdown file")
                continue
            docs[path] = parse_markdown(text)
            lengths[path] = len(text.splitlines())

    for source, (_, links) in docs.items():
        if files_to_check is not None and source not in files_to_check:
            continue
        for line, raw in links:
            location = f"{source}:{line}: {raw}"
            url = unescape(re.sub(r"\\([()])", r"\1", raw.strip("<>")))
            if online_root and url.startswith(online_root):
                url = "/" + url.removeprefix(online_root)
            if re.match(r"^[A-Za-z]:[\\/]|^file:", url, re.I):
                errors.append(f"{location} uses a workstation path")
                continue
            try:
                parts = urlsplit(url)
            except ValueError:
                errors.append(f"{location} is not a valid URL")
                continue
            if parts.scheme or parts.netloc:
                continue
            name, fragment = unquote(parts.path), unquote(parts.fragment)
            target = source
            if name:
                base = "" if name.startswith("/") or source == "driver/NOTICE.md" else posixpath.dirname(source)
                target = posixpath.normpath(posixpath.join(base, name.lstrip("/")))
                if source == "driver/NOTICE.md" and not name.startswith("/"):
                    if target not in _NOTICE:
                        errors.append(f"{location} has no STAGE-NOTICE.md package mapping")
                        continue
                    target = _NOTICE[target]
            if target in folders:
                if not fragment:
                    continue
                target = posixpath.normpath(posixpath.join(target, "README.md"))
            if target not in paths or not (root / target).is_file():
                errors.append(f"{location} points to missing or untracked {target}")
            elif fragment:
                if span := _LINES.fullmatch(fragment):
                    if target not in lengths:
                        with (root / target).open("rb") as stream:
                            lengths[target] = sum(1 for _ in stream)
                    if not 1 <= int(span[1]) <= int(span[2] or span[1]) <= lengths[target]:
                        errors.append(f"{location} has invalid range for {lengths[target]} lines")
                elif target not in docs or fragment not in docs[target][0]:
                    errors.append(f"{location} has no matching anchor in {target}")
    return errors
