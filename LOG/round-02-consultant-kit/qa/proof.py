"""Recreate and verify public development proofs outside the evaluator."""

import argparse
import base64
import hashlib
import io
import json
import os
import re
import zlib
from pathlib import Path

import numpy as np
import wire
from PIL import Image
from public_probe import LIMIT, MARK
from reader import check, js, sha


def png(im):
    stream = io.BytesIO()
    im.save(stream, format="PNG")
    return stream.getvalue()


def materialize(im, recipe, result):
    """Reproduce extraction using the run's settings, not a new model answer."""
    check(
        list(im.size) == list(recipe["size"]) and sha(im.tobytes()) == recipe["pixels"],
        "Wrong source pixels",
    )
    z = recipe["zone"]
    box = wire.crop_box(z["box"], im.size)
    info, views, svg, dxf = wire.build(
        im, box, recipe["labels"], recipe["run"], recipe["threshold"], layer=z["kind"]
    )
    check(
        sha(js(info["lines"]).encode()) == recipe["line_digest"],
        "Trace differs. Check source, dependencies and reader revision.",
    )
    _, ink, removed = wire.extract(
        im, box, recipe["labels"], recipe["run"], recipe["threshold"]
    )
    reference = wire.exposed(wire.raw_ink(im, box))
    files = {name + ".png": png(img) for name, img in views.items()}
    files.update(
        {
            "source.png": png(im.crop(box)),
            "six-views.png": png(wire.sheetproof(views)),
            "retained.png": png(Image.fromarray(~ink)),
            "masked.png": png(Image.fromarray(~removed)),
            "axis-source.png": png(
                Image.fromarray(~np.logical_or(reference["H"], reference["V"]))
            ),
            "wire.svg": svg.encode(),
            "wire.dxf": dxf.encode(),
            "wire.json": js(info).encode(),
            "recipe.json": js(recipe).encode(),
            "decision.json": js(result).encode(),
        }
    )
    files["SHA256SUMS"] = "".join(
        sha(v) + "  " + k + "\n" for k, v in sorted(files.items())
    ).encode()
    return files


def save(root, im, recipe, result):
    key = recipe["zone"]["id"]
    check(
        re.fullmatch(r"sheet(?:/\d+)?/r\d+", key) is not None
        and recipe["trial"] in (1, 2),
        "Unknown region ID",
    )
    folder = root / key / ("attempt-" + str(recipe["trial"]))
    files = materialize(im, recipe, result)
    folder.mkdir(parents=True, exist_ok=True)
    for k, bs in files.items():
        path = folder / k
        tmp = path.with_suffix(path.suffix + ".partial")
        tmp.write_bytes(bs)
        tmp.replace(path)
        check(path.read_bytes() == bs, "Proof write mismatch")
    return folder


def events(log):
    blocks = {}
    trailer = None
    total = 0
    for line in log.splitlines():
        if line.startswith(MARK + "_END "):
            check(trailer is None, "Multiple sessions. Supply one trial only.")
            trailer = line.split()[1:]
        if not line.startswith(MARK + " "):
            continue
        _, n, signature, offset, size, part = line.split()
        n, offset, size = int(n), int(offset), int(size)
        check(0 < size <= LIMIT and len(part) <= 3400, "Invalid proof record size")
        total += len(part)
        check(total <= LIMIT, "Oversize proof journal")
        sig, block, length = blocks.setdefault(n, (signature, [], size))
        check(
            length == size and sig == signature and offset == sum(map(len, block)),
            "Truncated or duplicated journal",
        )
        block.append(part)
    check(
        blocks and trailer and int(trailer[0]) == len(blocks),
        "Missing, truncated or empty journal. Keep the trial log.",
    )
    chain = hashlib.sha256()
    rows = []
    for n in range(1, len(blocks) + 1):
        signature, parts, size = blocks[n]
        text = "".join(parts)
        check(len(text) == size, "Incomplete proof journal")
        raw = base64.b64decode(text, validate=True)
        check(sha(raw) == signature, "Damaged proof event")
        chain.update(raw)
        inflater = zlib.decompressobj()
        payload = inflater.decompress(raw, max_length=4000000)
        check(
            inflater.eof and not inflater.unused_data,
            "Truncated or oversize proof record",
        )
        rows.append(json.loads(payload))
    check(chain.hexdigest() == trailer[1], "Session checksum mismatch")
    return rows


def recover(log, images, dest):
    records = events(log.read_text(errors="replace"))
    sources = {}
    for f in images:
        with Image.open(f) as raw:
            im = wire.rgb(raw)
        sources[sha(im.tobytes())] = f
    final = {}
    for e in records:
        r = e["recipe"]
        check(r["pixels"] in sources, "Missing original image for " + r["sheet"])
        k = (r["zone"]["id"], r["trial"])
        if k in final:
            check(
                final[k]["recipe"] == r and final[k]["result"]["status"] == "prepared",
                "Event order differs",
            )
        else:
            check(e["result"]["status"] == "prepared", "Missing initial proof")
        final[k] = e
    root = dest / "output" / "proof"
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    index = []
    for e in final.values():
        r = e["recipe"]
        file = sources[r["pixels"]]
        with Image.open(file) as raw:
            im = wire.rgb(raw)
        path = save(root, im, r, e["result"])
        index.append(
            dict(
                source=file.name,
                path=path.relative_to(root).as_posix(),
                status=e["result"]["status"],
                name=r["zone"]["name"],
            )
        )
    (root / "index.json").write_text(json.dumps(index, indent=2))
    return root, index


if __name__ == "__main__":
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("log", type=Path)
    p.add_argument("destination", type=Path)
    p.add_argument("images", nargs="+", type=Path)
    a = p.parse_args()
    root, rows = recover(a.log, a.images, a.destination)
    print("Recovered", len(rows), "attempts in", root)
