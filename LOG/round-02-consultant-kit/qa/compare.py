"""Public manual-box study. No provider or evaluation code. Run from kit root."""

import argparse
import asyncio
import json
from pathlib import Path

import cv2
from PIL import Image
from proof import recover
from public_probe import Recorder
from reader import js, sha
from wire import build, metrics, raw_ink, render, rgb, seam_errors, seam_evidence


def controls(region, lines, tests):
    data = {}
    for name, (left, top, right, bottom) in tests.items():
        h = top == bottom
        assert (h and left < right) or (not h and left == right and top < bottom)
        coords = (1, 3) if h else (0, 2)
        same = [[*v[:4], 1] for v in lines if v[coords[0]] == v[coords[1]]]
        m = render(region, same).astype("uint8")
        pixels = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3)))[
            top : bottom + 1, left : right + 1
        ]
        assert pixels.size == max(bottom - top, right - left) + 1
        data[name] = {
            "covered": int(pixels.sum()),
            "length": int(pixels.size),
            "pass": bool(20 * pixels.sum() >= 19 * pixels.size),
        }
    return data


def compare(images, baseline, destination):
    layouts = json.loads(Path(__file__).with_name("regions.json").read_text())
    spans = json.loads(Path(__file__).with_name("control_spans.json").read_text())
    output = {}
    destination.mkdir(parents=True, exist_ok=False)
    log = []
    recorder = Recorder(log.append)
    seen = []
    for num, (sid, regions) in enumerate(layouts.items(), start=1):
        path = images / (sid + ".png")
        im = rgb(Image.open(path))
        seen.append(path)
        previous = baseline / sid
        words = json.loads((previous / "words.json").read_text())["words"]
        masks = [
            w["box"] for w in words if w["confidence"] >= 80 and len(w["text"]) >= 2
        ]
        for idx, (zone, box) in enumerate(regions.items()):
            ident = sid + "/" + zone
            old = json.loads((previous / (zone + ".json")).read_text())
            assert list(box) == old["box"]
            new = build(im, box, masks, layer="drawing")[0]
            source = raw_ink(im, box)
            # Freeze round-one mask for an apples-to-apples raw diagnostic.
            x, y, r, b = box
            for a, c, d, e in masks:
                if a < r and d > x and c < b and e > y:
                    source[
                        max(0, c - y) : min(b, e) - y, max(0, a - x) : min(r, d) - x
                    ] = False
            values = {}
            for version, info in (("original", old), ("revised", new)):
                comparison = metrics(source, render(box, info["lines"]))["all"]
                if version == "original":
                    assert comparison == old["metrics"]["all"], ident
                axis = seam_evidence(im, box, info["lines"])
                values[version] = dict(
                    axis=axis,
                    failures=seam_errors(axis),
                    original_mask=comparison,
                    own_mask=info["metrics"]["all"],
                    control=controls(box, info["lines"], spans.get(ident, {})),
                )
            output[ident] = values
            recipe = dict(
                sheet=f"sheet/{num}",
                pixels=sha(im.tobytes()),
                size=im.size,
                zone=dict(id=f"sheet/{num}/r{idx}", box=box, name=zone, kind="drawing"),
                trial=1,
                labels=masks,
                run=7,
                threshold=182,
                defect="initial",
                line_digest=sha(js(new["lines"]).encode()),
            )
            asyncio.run(recorder.capture(im, recipe, {"status": "prepared"}))
            asyncio.run(
                recorder.capture(im, recipe, {"status": "offline-only", "model": False})
            )
    recorder.finish()
    journal = destination / "offline-journal.txt"
    journal.write_text("\n".join(log) + "\n")
    root, idx = recover(journal, seen, destination)
    assert len(idx) == len(output)
    summary = {}
    for v in ("original", "revised"):
        data = [row[v] for row in output.values()]
        screen = sum(not row["failures"] for row in data)
        points = [obj for row in data for obj in row["control"].values()]
        summary[v] = {
            "regions": len(data),
            "screen_met": screen,
            "spans": len(points),
            "spans_met": sum(p["pass"] for p in points),
            "min_span_fraction": min(p["covered"] / p["length"] for p in points),
            "min_wire_support": min(
                n["precision"]
                for row in data
                for k, n in row["axis"].items()
                if k != "all" and n["wire_px"]
            ),
            "min_axis_coverage": min(
                n[t]["coverage"]
                for row in data
                for k, n in row["axis"].items()
                if k != "all"
                for t in ("H", "V")
                if n[t]["ink_px"]
            ),
        }
    summary["recovered_attempts"] = len(idx)
    summary["journal_bytes"] = journal.stat().st_size
    summary["source_sha256"] = {p.name: sha(p.read_bytes()) for p in seen}
    (destination / "measurements.json").write_text(
        json.dumps({"summary": summary, "views": output}, indent=2) + "\n"
    )
    print(json.dumps(summary, indent=2))
    print(root)
    for k in ["A-101/equipment-plan", "A-301/section", "A-301/floor"]:
        print(
            k,
            [
                (v, d["original_mask"]["coverage"], d["own_mask"]["coverage"])
                for v, d in output[k].items()
            ],
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("images", type=Path)
    p.add_argument("baseline", type=Path)
    p.add_argument("destination", type=Path)
    args = p.parse_args()
    compare(args.images, args.baseline, args.destination)
