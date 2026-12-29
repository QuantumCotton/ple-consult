"""Local preflight, separate from model runs. Raw word candidates remain provisional."""

import concurrent.futures as cf
import csv
import io
import json
import subprocess
import sys
from pathlib import Path

import wire
from PIL import Image


def read_one(item):
    name, regions = item
    path = source / (name + ".png")
    im = wire.rgb(Image.open(path))
    dst = root / name
    dst.mkdir(exist_ok=True, parents=True)
    words = []
    for n, (core, box) in enumerate(wire.tiles(im.size, 820, 48)):
        a, b, c, d = box
        img = im.crop(box).resize(((c - a) * 3, (d - b) * 3), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, "PNG")
        r = subprocess.run(
            ["tesseract", "stdin", "stdout", "--psm", "11", "tsv"],
            input=buf.getvalue(),
            check=True,
            capture_output=True,
            timeout=60,
        )
        rows = csv.DictReader(
            io.StringIO(r.stdout.decode(errors="replace")),
            delimiter="\t",
            quoting=csv.QUOTE_NONE,
        )
        for row in rows:
            if row["level"] != "5" or not row["text"]:
                continue
            l, t, w, h = [int(row[k]) for k in ("left", "top", "width", "height")]
            cx = a + (l + w / 2) / 3
            cy = b + (t + h / 2) / 3
            if not (core[0] <= cx < core[2] and core[1] <= cy < core[3]):
                continue
            words.append(
                dict(
                    text=row["text"],
                    box=[
                        a + l // 3,
                        b + t // 3,
                        a + (l + w + 2) // 3,
                        b + (t + h + 2) // 3,
                    ],
                    confidence=round(float(row["conf"]), 2),
                    tile=n,
                )
            )
    (dst / "words.json").write_text(
        json.dumps(
            dict(sheet=name, status="OCR only, visually verify", words=words),
            ensure_ascii=False,
        )
    )
    masks = [w["box"] for w in words if w["confidence"] >= 80 and len(w["text"]) >= 2]
    summary = {}
    for title, box in regions.items():
        info, proof, svg, dxf = wire.build(im, box, masks, layer=title)
        (dst / (title + ".json")).write_text(json.dumps(info))
        (dst / (title + ".svg")).write_text(svg)
        (dst / (title + ".dxf")).write_text(dxf)
        wire.sheetproof(proof).save(dst / (title + "-proof.png"))
        summary[title] = [len(info["lines"]), info["metrics"]["all"]]
    print(name, len(words), [(k, v[0]) for k, v in summary.items()], flush=True)
    return name, dict(
        ocr_candidates=len(words),
        below80=sum(w["confidence"] < 80 for w in words),
        regions=summary,
    )


if __name__ == "__main__":
    source, root = map(Path, sys.argv[1:3])
    layout = json.loads(Path(sys.argv[3]).read_text())
    with cf.ThreadPoolExecutor(max_workers=3) as pool:
        data = dict(pool.map(read_one, layout.items()))
    (root / "index.json").write_text(json.dumps(data, indent=2))
