"""Build the offline stage comparison in the checkout's ignored .local folder."""

import csv
import json
from pathlib import Path


def main():
    here = Path(__file__).resolve().parent
    with (here / "worlds.csv").open(encoding="utf-8-sig", newline="") as f:
        data = list(csv.DictReader(f))
    template = (here / "compare.html.in").read_text(encoding="utf-8")
    page = template.replace("WORLD_DATA", json.dumps(data).replace("<", "\\u003c"))
    out = here.parents[1] / ".local" / "stage-comparison.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
