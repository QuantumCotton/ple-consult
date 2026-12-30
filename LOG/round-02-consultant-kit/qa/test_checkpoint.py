import argparse
import asyncio
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import save_read
from fixture_seam import counted_box
from PIL import Image, ImageDraw


class Recorded:
    def __init__(self, session):
        self.api = "http://127.0.0.1/unused"
        self.name = "fixture"

    calls = 0

    async def __call__(self, role, prompt, images):
        Recorded.calls += 1
        if role == "Sheet index":
            return dict(
                regions=[dict(name="frame", kind="drawing", box=[0, 0, 1000, 1000])]
            )
        if role == "Transcription":
            return dict(no_text=True, words=[])
        if role == "Seam inspector":
            return dict(
                accept=True,
                **counted_box(),
                findings=[],
                features="box",
                quadrants=dict.fromkeys(["NW", "NE", "SW", "SE"], "verified edge"),
            )
        if role == "Registration":
            return dict(status="unscaled", reason="schematic")
        raise AssertionError(role)


class Checkpoint(unittest.TestCase):
    def test_no_repeat_and_new_revision(self):
        with TemporaryDirectory() as d, patch.object(save_read, "Model", Recorded):
            Recorded.calls = 0
            root = Path(d)
            im = Image.new("RGB", (90, 90), "white")
            ImageDraw.Draw(im).rectangle((10, 10, 80, 80), outline="black")
            f = root / "sketch.png"
            im.save(f)
            args = argparse.Namespace(output=root / "out", images=[f])
            asyncio.run(save_read.run(args))
            self.assertEqual(Recorded.calls, 4)
            asyncio.run(save_read.run(args))
            self.assertEqual(Recorded.calls, 4)
            im.putpixel((10, 10), (13, 13, 13))
            im.save(f)
            asyncio.run(save_read.run(args))
            self.assertEqual(Recorded.calls, 8)
            self.assertEqual(len(list(args.output.rglob("r0.dxf"))), 2)
            self.assertEqual(len(list(args.output.rglob("r0-*.png"))), 12)


if __name__ == "__main__":
    unittest.main()
