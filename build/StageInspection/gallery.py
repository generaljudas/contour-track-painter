"""A portable contact sheet and keyboard viewer, with no server or external assets."""
from html import escape
import json
from pathlib import Path


def build_label(info):
    parts = [label + str(info[key]) for key, label in (
        ("forest_writer", "Forest writer "), ("forest_terrain", "Terrain "), ("plan", "Plan ")
    ) if key in info]
    return " · ".join(parts)


def publish(info, folder):
    ready = [s for s in info["shots"] if "file" in s]
    data = json.dumps(info, indent=2, allow_nan=False)
    (folder / "route.json").write_text(data, encoding="utf8")
    if not ready:
        return
    cards = []
    for shot in ready:
        file = escape(shot["file"], quote=True)
        label = f"{shot['metres']/1000:.3f} km"
        view = escape(shot["view"].title())
        if shot.get("feature"):
            label += " · " + escape(shot["feature"])
        label += {"none": " · No nearby instances", "unknown": " · Check unavailable",
                  "incomplete": " · Streaming incomplete"}.get(
            shot.get("instances"), "")
        cards.append(f'<a href="{file}" data-view="{view}"><img loading="lazy" src="{file}" alt="{view} at {label}">'
                     f'<span>{label}<small>{view}</small></span></a>')
    options = "".join(f'<option>{escape(view.title())}</option>'
                      for view in dict.fromkeys(s["view"] for s in ready))
    total = len(info["shots"])
    label = build_label(info)
    page = (Path(__file__).with_name("viewer.html").read_text(encoding="utf8")
            .replace("@build@", f"<p>{escape(label)}</p>" if label else "")
            .replace("@title@", escape(info["title"]))
            .replace("@length@", f"{info['length']/1000:.3f}")
            .replace("@count@", f"{len(ready)} / {total}")
            .replace("@note@", escape(info.get("note", "ACR replay · Clear noon · Dry")))
            .replace("@options@", options)
            .replace("@cards@", "\n".join(cards)))
    (folder / "index.html").write_text(page, encoding="utf8")
