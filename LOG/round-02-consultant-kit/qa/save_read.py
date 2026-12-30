"""Separate local development tool. Only use on authorized public development drawings.
It is deliberately outside the candidate and is never consumed by serve.py.
"""

import argparse
import asyncio
import io
import json
import os
from pathlib import Path

import wire
from gateway import Model
from PIL import Image
from proof import save
from reader import js, read_sheet, sha
from wire import boards, extract


class Local:
    def time_left(self):
        return 21600

    async def usage(self, model, i, o, c):
        print("tokens", i, "input", o, "output", flush=True)


def atomic(f, blob):
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(f.suffix + ".partial")
    tmp.write_bytes(blob)
    tmp.replace(f)


async def run(args):
    model = Model(Local())
    code = Path(__file__).resolve().parents[1] / "entry"
    rev = sha(
        b"".join(
            (code / x).read_bytes() for x in ("reader.py", "wire.py", "gateway.py")
        )
    )
    for path in args.images:
        blob = path.read_bytes()
        key = sha(js([sha(blob), model.name, model.api, rev]).encode())
        dst = args.output / key

        async def resumable(role, prompt, images):
            ident = sha(js([role, prompt, images]).encode())
            f = dst / "calls" / (ident + ".json")
            if f.exists():
                packet = json.loads(f.read_text())
                if packet["sha"] == sha(js(packet["answer"]).encode()):
                    return packet["answer"]
                raise ValueError(
                    "Checkpoint checksum failed. Quarantine the damaged directory."
                )
            answer = await model(role, prompt, images)
            atomic(f, js(dict(answer=answer, sha=sha(js(answer).encode()))).encode())
            return answer

        book = {}
        assets = {}
        im = wire.rgb(Image.open(io.BytesIO(blob)))

        async def on_region(source, recipe, result):
            save(dst / "output" / "proof", source, recipe, result)

        if hasattr(model, "begin_read"):
            model.begin_read(1)
            model.next_sheet()
        await read_sheet(resumable, im, "sheet", book, assets, capture=on_region)
        for label, data in assets.items():
            dest = dst / label
            atomic(dest, data)
            if label.endswith(".json"):
                v = json.loads(data)
                _, mask, _ = extract(
                    im, v["box"], v["labels"], v["min_run"], v["threshold"]
                )
                proof = boards(im, v["box"], v["lines"], mask)
                for name, img in proof.items():
                    buf = io.BytesIO()
                    img.save(buf, "PNG")
                    atomic(
                        dest.with_name(dest.stem + "-" + name + ".png"), buf.getvalue()
                    )
        atomic(dst / "records.json", js(book).encode())
        manifest = dict(
            source=path.name,
            sha=sha(blob),
            model=model.name,
            revision=rev,
            digest={
                str(f.relative_to(dst)): sha(f.read_bytes())
                for f in dst.rglob("*")
                if f.is_file() and f.name != "index.json" and f.suffix != ".partial"
            },
        )
        atomic(dst / "index.json", js(manifest).encode())
        print(path.name, "=>", dst, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("images", type=Path, nargs="+")
    a = p.parse_args()
    os.umask(0o077)
    asyncio.run(run(a))
