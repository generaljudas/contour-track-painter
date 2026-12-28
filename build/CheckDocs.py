"""Check the source guides, reader navigation and Windows guide layout."""

import argparse
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import unquote, urlsplit
from urllib.request import urlopen

import Package
from doc_links import check_links, parse_markdown

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = "generaljudas/contour-track-painter"
RELEASES = f"https://github.com/{REPOSITORY}/releases/"
STATUS = "docs/status.md"
INDEX = "docs/engineering.md"
EDITOR = r"v\d+\.\d+\.\d+"
STAGES = r"christmas-rally-r\d+"


def navigation(docs):
    """Find guides reachable from README, ignoring examples in fenced code."""
    edges = {}
    errors = []
    for source, body in docs.items():
        edges[source] = set()
        for _, url in parse_markdown(body)[1]:
            parts = urlsplit(url)
            if parts.scheme or parts.netloc or not parts.path:
                continue
            name = unquote(parts.path)
            target = posixpath.normpath(posixpath.join(posixpath.dirname(source), name)).lstrip("/")
            if target not in docs and target + "/README.md" in docs:
                target += "/README.md"
            edges[source].add(target)
    for source in ("README.md", "AGENTS.md", "docs/development.md"):
        for target in (INDEX, STATUS):
            if target not in edges.get(source, set()):
                errors.append(f"{source}: add a direct link to {target}")
    seen = set()
    pending = ["README.md"]
    while pending:
        path = pending.pop()
        if path not in seen and path in docs:
            seen.add(path)
            pending.extend(edges[path] - seen)
    for path in sorted(docs.keys() - seen):
        if not path.startswith(".github/"):
            errors.append(f"{path}: unreachable from README.md, link it from the relevant guide")
    return errors


def portable_links(root, tracked):
    """Exercise the actual packager on a temporary documentation fixture."""
    with tempfile.TemporaryDirectory(prefix="contour-guides-") as tmp:
        out = Path(tmp)
        shutil.copyfile(root / "LICENSE", out / "LICENSE")
        # BuildHost copies top-level app modules and guides. The sample data
        # directory ships intact. Only the Markdown bodies matter for this test.
        for source in tracked:
            path = PurePosixPath(source)
            if not source.startswith("app/") or path.match("app/test_*.py"):
                continue
            if not (source.startswith(("app/sample-data/", "app/ui/", "app/engine/"))
                    or (len(path.parts) == 2 and path.suffix in {".md", ".py", ".cmd", ".txt"})):
                continue
            dest = out / path.relative_to("app")
            dest.parent.mkdir(exist_ok=True, parents=True)
            if path.suffix == ".md":
                shutil.copyfile(root / path, dest)
            else:
                dest.touch()
        Package.write_guides(out)
        layout = {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()}
        return ["Windows guides / " + msg for msg in check_links(out, layout)]


def tags(text, pattern):
    return set(re.findall(re.escape(RELEASES) + r"(?:tag|download)/(" + pattern + r")(?=[/#\s)\"'])", text))


def download_links(docs, page, catalog_tag, page_assets):
    """Read the two published tags independently of any pending editor version."""
    errors = []
    selected = []
    for pattern, label in ((EDITOR, "editor"), (STAGES, "stage")):
        baseline = tags(docs[STATUS], pattern)
        if len(baseline) != 1:
            errors.append(f"{STATUS}: expected one published {label} tag, found {sorted(baseline)}")
            continue
        tag = next(iter(baseline))
        selected.append(tag)
        guides = ["README.md", "docs/getting-started.md", "docs/beta.md", STATUS]
        if pattern == STAGES:
            guides.append("driver/README.md")
        for name in guides:
            if tags(docs[name], pattern) != baseline:
                errors.append(f"{name}: use {tag} for the current {label} links")
            if pattern == EDITOR:
                # Older versions can legitimately appear in migration notes.
                labels = re.findall(r"\[([^\]]*)\]\(" + re.escape(RELEASES + "tag/" + tag) + r"\)", docs[name])
                versions = re.findall(r"\d+\.\d+\.\d+", " ".join(labels))
                if set(versions) != {tag[1:]}:
                    errors.append(f"{name}: show the editor version {tag[1:]} on its download link")
        if pattern == STAGES:
            if tags(page, pattern) != baseline or RELEASES + "tag/" + tag not in page:
                errors.append(f"docs/index.html: align download and checksum links with {tag}")
            if catalog_tag != tag:
                errors.append(f"app/stage_releases.py: recovery tag {catalog_tag} differs from {tag}")
            assets = set(re.findall(re.escape(RELEASES + "download/" + tag + "/") + r'([^"\s<>]+)', page))
            if assets != page_assets:
                errors.append(f"docs/index.html: check stage files {sorted(assets ^ page_assets)}")
    return errors, selected


def stage_assets():
    # The release has two Kuri Bush parts for recovery. The public stage page lists three other ZIPs.
    from stage_releases import TAG, PACKAGES, STAGE_TAGS

    assets = {name: (size, digest) for key, (name, size, digest) in PACKAGES.items() if key != "kuri" and key not in STAGE_TAGS}
    page_assets = set(assets)
    joined, size, _ = PACKAGES["kuri"]
    parts = json.loads((ROOT / "build/kuri-r2.json").read_text(encoding="utf-8"))
    if ([r["name"] for r in parts] != [joined + ".001", joined + ".002"]
            or sum(r["size"] for r in parts) != size):
        raise ValueError("build/kuri-r2.json: part names or sizes disagree with the joined ZIP")
    assets.update({r["name"]: (r["size"], r["sha256"]) for r in parts})
    separate = {tag: {PACKAGES[k][0]: PACKAGES[k][1:] for k, t in STAGE_TAGS.items() if t == tag}
                for tag in set(STAGE_TAGS.values())}
    return TAG, page_assets, assets, separate


def published_checks(releases, editor, stages, expected):
    errors = []
    public = {r["tag_name"]: r for r in releases if not r["draft"]}
    for tag, pattern in ((editor, EDITOR), (stages, STAGES)):
        newest = next((t for t in public if re.fullmatch(pattern, t)
                       and (pattern != EDITOR or not public[t]["prerelease"])), None)
        if newest != tag:
            errors.append(f"{STATUS}: expected {tag}, latest matching public release is {newest}")
    name = f"Contour-{editor[1:]}-windows.zip"
    editor_files = {a["name"] for a in public.get(editor, {}).get("assets", [])}
    if not {name, name + ".sha256"} <= editor_files:
        errors.append(f"{editor}: missing Windows ZIP or matching checksum sidecar")
    return errors + check_assets(public, stages, expected)


def check_assets(public, stages, expected):
    errors = []
    files = {a["name"]: (a["size"], a.get("digest")) for a in public.get(stages, {}).get("assets", [])}
    for name, (size, digest) in expected.items():
        if files.get(name) != (size, "sha256:" + digest):
            errors.append(f"{stages}: check published name, size and digest of {name}")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--published", action="store_true", help="also read public GitHub release metadata")
    args = parser.parse_args()
    tracked = set(subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")) - {""}
    errors = check_links(ROOT, tracked, online_root=Package.REPO)
    if errors:
        raise SystemExit("\n".join(errors))
    docs = {p: (ROOT / p).read_text(encoding="utf-8-sig") for p in tracked if p.endswith(".md")}
    errors.extend(navigation(docs))
    errors.extend(portable_links(ROOT, tracked))
    sys.path.insert(1, str(ROOT / "app"))
    stage_tag, page_assets, assets, separate = stage_assets()
    page = (ROOT / "docs/index.html").read_text(encoding="utf-8")
    issues, selected = download_links(docs, page, stage_tag, page_assets)
    errors.extend(issues)
    for tag, entries in separate.items():
        for name in entries:
            if RELEASES + "download/" + tag + "/" + name not in page or RELEASES + "tag/" + tag not in page:
                errors.append(f"docs/index.html: check download and checksum links for {name}")
        for guide in ("README.md", STATUS, "docs/getting-started.md", "docs/beta.md", "driver/README.md"):
            if RELEASES + "tag/" + tag not in docs[guide]:
                errors.append(f"{guide}: add the {tag} checksum link")
    if args.published and not errors:
        with urlopen(f"https://api.github.com/repos/{REPOSITORY}/releases?per_page=100", timeout=20) as response:
            releases = json.load(response)
        errors.extend(published_checks(releases, *selected, assets))
        public = {r["tag_name"]: r for r in releases if not r["draft"]}
        for tag, entries in separate.items():
            errors.extend(check_assets(public, tag, entries))
    if errors:
        raise SystemExit("\n".join(errors))
    mode = "including GitHub metadata" if args.published else "offline"
    print(f"Verified {len(docs)} Markdown files, navigation, Windows guide links and "
          f"{' / '.join(selected + sorted(separate))} downloads ({mode}).")


if __name__ == "__main__":
    main()
