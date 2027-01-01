"""Compare corresponding replay photos offline. No game or Python packages required."""
import argparse
from bisect import bisect_left
import json
import math
import os
from pathlib import Path
import re
from urllib.parse import quote

from gallery import build_label


def frame(shot, root, output):
    name = shot["file"]
    if not re.fullmatch(r"[0-9]{4,}-[a-z]+(?:-(?:left|right))?\.jpg", name):
        raise ValueError("Expected a local Stage Inspection photo name.")
    photo = root / name
    if not photo.is_file() or photo.resolve().parent != root.resolve():
        raise ValueError("Missing or redirected review photo.")
    try:
        src = quote(Path(os.path.relpath(photo, output.parent)).as_posix())
    except ValueError:  # Windows paths on separate drives
        src = photo.resolve().as_uri()
    return dict(src=src, metres=shot["metres"], instances=shot.get("instances", "unknown"))


def pairs(before, after, output, offset=0.):
    """Match the same road in two builds, allowing a cropped copy to change origin."""
    left, right = [json.loads((folder / "route.json").read_bytes()) for folder in (before, after)]
    if not math.isfinite(offset):
        raise ValueError("Use a finite start offset in metres.")
    for key in ("wetness_percent", "lighting"):
        if left.get(key, 0) != right.get(key, 0):
            raise ValueError("Use the same starting wetness and exposure setting in both reviews.")

    def photos(info):
        return [s for s in info["shots"] if "file" in s and s.get("instances") != "incomplete"]

    a, b = photos(left), photos(right)
    ordered = sorted(b, key=lambda s: (s["view"], s["metres"]))
    keys = [(s["view"], s["metres"]) for s in ordered]
    if len(set(keys)) != len(keys):
        raise ValueError("Choose each view once per station.")
    rows, shifts, used = [], [], set()
    for first in a:
        view, station = first["view"], first["metres"] - offset
        pos = bisect_left(keys, (view, station - .001))
        if pos == len(keys) or keys[pos][0] != view or abs(keys[pos][1] - station) > .001:
            continue
        if pos in used:
            raise ValueError("Ambiguous photo pair at the same station.")
        used.add(pos)
        last = ordered[pos]
        p, q = first["pose"], last["pose"]
        if (len(p) != 6 or len(q) != 6 or not all(math.isfinite(x) for x in p + q)
                or abs(p[3] - q[3]) > .02 or abs(math.remainder(p[4] - q[4], 360.)) > .02
                or abs(p[5] - q[5]) > .001):
            raise ValueError(f"Camera angles differ at {station:.3f} m.")
        delta = [(x - y) / 100 for x, y in zip(p[:3], q[:3])]
        reference = shifts[0] if offset and shifts else (delta if offset else [0., 0., 0.])
        if math.dist(delta, reference) > .02:
            raise ValueError(f"Camera positions differ at {station:.3f} m.")
        shifts.append(delta)
        rows.append(dict(view=view, before=frame(first, before, output), after=frame(last, after, output)))
    if not rows or (offset and len({row["before"]["metres"] for row in rows}) < 2):
        raise ValueError("No matched photos. Cropped runs need at least two common stations.")
    return dict(before=left["title"], after=right["title"], rows=rows,
                original_build=build_label(left), revised_build=build_label(right),
                skipped=len(left["shots"]) + len(right["shots"]) - 2*len(rows))


def publish(before, after, output, offset=0.):
    report = pairs(before, after, output, offset)
    data = json.dumps(report, allow_nan=False).replace("<", r"\u003c")
    page = Path(__file__).with_name("compare.html").read_text(encoding="utf8")
    if output.suffix.lower() != ".html":
        raise ValueError("Choose an HTML filename for the comparison.")
    with output.open("x", encoding="utf8") as stream:
        stream.write(page.replace("@photos@", data))
    return len(report["rows"])


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("before", type=Path)
    args.add_argument("after", type=Path)
    args.add_argument("output", type=Path)
    args.add_argument("--offset", type=float, default=0.,
                      help="Start of the second route in metres along the first route")
    options = args.parse_args()
    print(publish(options.before, options.after, options.output, options.offset), "matched views")
