import json
import sys
from pathlib import Path

from PIL import Image
from wire import uri

s = Path(sys.argv[1])
root = Path("audit")
info = json.loads((root / "diagnostic.json").read_text())
data = json.loads(Path("readback.json").read_text())
p = Path("../scratch-ple/exam400k/avsc/output")
scene = json.loads((p / "v2-scene.json").read_text())
rows = {
    k: [
        [b["x0"], r["y"][0], b["x1"], r["y"][1]] for b in r["bays"] if b["kind"] != "CA"
    ]
    for k, r in scene["rows"].items()
}
box = scene["room"]


def px(e):
    a, b = e["lo"][:2]
    c, d = e["hi"][:2]
    return [
        round(n, 3)
        for n in [
            box["x0"] + a * 355 / 27000,
            box["y1"] - d * 275 / 21000,
            box["x0"] + c * 355 / 27000,
            box["y1"] - b * 275 / 21000,
        ]
    ]


placed = {
    k: [px(e) for e in data["items"] if e["name"].startswith("RACK-" + k)] for k in rows
}
names = json.loads(Path("qa/regions.json").read_text())
sheets = {}
for name, regions in names.items():
    base = root / "preflight" / name
    words = json.loads((base / "words.json").read_text())["words"]
    sheets[name] = dict(
        img=uri(Image.open(s / (name + ".png"))),
        areas={n: json.loads((base / (n + ".json")).read_text()) for n in regions},
        words=[[x["text"], *x["box"], round(x["confidence"])] for x in words],
    )
d = dict(sheets=sheets, rows=rows, placed=placed, axis=info["row_centres_mm"])
t = (
    Path("qa/review.tpl")
    .read_text()
    .replace(
        "__DATA__",
        json.dumps(d, separators=(",", ":"), ensure_ascii=True).replace("<", "\\u003c"),
    )
)
Path("PLE-Wire-Review.html").write_text(t)
print(len(t), sum(len(x["words"]) for x in sheets.values()))
