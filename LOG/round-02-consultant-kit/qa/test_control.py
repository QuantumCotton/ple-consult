import asyncio
import unittest

import numpy as np
from control import Ledger, calculate, confirm_sources, reconcile, validate_plan
from fixture_seam import counted_box
from PIL import Image, ImageDraw
from reader import local_words, read_sheet
from solid import components, inspect
from wire import boards, build, calibrate, metrics, tiles


def plan():
    return dict(
        outputs=[dict(path="answer.txt", type="file")],
        drawings=[],
        requirements={"R1": "quantity"},
        jobs=[
            dict(id="north", scope="zone", needs=[]),
            dict(id="south", scope="other", needs=[]),
            dict(id="shared", scope="both", needs=["north", "south"]),
        ],
    )


def review(stamp):
    return dict(
        digest=stamp,
        decision="pass",
        issues=[],
        checks={"R1": {"pass": True, "method": "read", "evidence": "line 1"}},
    )


def prep():
    flow = Ledger(plan())
    for key in ("foundation", "trade/north", "trade/south", "trade/shared"):
        flow.accept(key, {"summary": key})
    return flow


class Control(unittest.TestCase):
    def test_not_a_magic_phrase(self):
        flow = Ledger(plan())
        with self.assertRaises(ValueError):
            flow.release("done")
        with self.assertRaises(ValueError):
            flow.assemble({"answer.txt": "hash"}, "done")
        with self.assertRaises(ValueError):
            flow.accept("trade/shared", {})
        with self.assertRaises(ValueError):
            flow.accept("stranger", {})

    def test_owner_revision(self):
        flow = prep()
        stamp = flow.assemble({"answer.txt": "v1"}, "here")
        flow.review(review(stamp), {"mechanical": True})
        flow.accept("trade/north", dict(revised=True))
        self.assertNotIn("trade/shared", flow.rows)
        self.assertIn("trade/south", flow.rows)
        with self.assertRaises(ValueError):
            flow.release(stamp)
        flow.accept("trade/shared", dict(revised=True))
        new = flow.assemble({"answer.txt": "v2"}, "here")
        with self.assertRaises(ValueError):
            flow.review(review(stamp), {"mechanical": True})
        flow.review(review(new), {"mechanical": True})
        flow.release(new)
        self.assertEqual(flow.state, "released")

    def test_calculator(self):
        self.assertEqual(calculate("(5-1)*600+1200/2"), 3000.0)
        for value in ["3/0", 'open("source")', "2**9999", "1e309"]:
            with self.assertRaises(ValueError):
                calculate(value)

    def test_gate(self):
        f = prep()
        stamp = f.assemble({"answer.txt": "one"}, "summary")
        with self.assertRaises(ValueError):
            f.review(review(stamp), {"mechanical": False})
        with self.assertRaises(ValueError):
            f.review(dict(review(stamp), checks={}), {"test": True})
        with self.assertRaises(ValueError):
            f.release(stamp)

    def test_sources(self):
        v = {
            "summary": "read",
            "open": [],
            "facts": [dict(source="S", locator="a1", value=21, quote="21")],
        }
        with self.assertRaises(ValueError):
            confirm_sources(v, {})
        with self.assertRaises(ValueError):
            confirm_sources(v, {"S": "12"})
        confirm_sources(v, {"S": "21"})
        with self.assertRaises(ValueError):
            reconcile(
                {
                    "counts": [
                        dict(source="S", category="type", observed=4, expected=5)
                    ],
                    "conflicts": [],
                }
            )

    def test_consistency(self):
        p = plan()
        p["jobs"][0]["needs"] = ["shared"]
        with self.assertRaises(ValueError):
            validate_plan(p)
        p = plan()
        p["outputs"][0]["path"] = "model.ifc"
        with self.assertRaises(ValueError):
            validate_plan(p)


class Wire(unittest.TestCase):
    def test_large_masks(self):
        a = np.zeros((22, 21), bool)
        a[5, :] = 1
        a[17, :] = 1
        b = a.copy()
        b[17, :] = 0
        m = metrics(a, b, 0)
        self.assertEqual(1, m["all"]["precision"])
        self.assertEqual(0.5, m["all"]["coverage"])
        self.assertIsNone(m["SW"]["precision"])
        self.assertEqual(m["SE"]["coverage"], 0.0)

    def test_boards(self):
        a = Image.new("RGB", (31, 23), "#6e8a33")
        views = boards(a, (0, 0, 31, 23), [], np.zeros((23, 31), bool))
        for l, r in [("split", "swap"), ("quarters", "inverse")]:
            v = np.array(views[l])
            w = np.array(views[r])
            np.testing.assert_array_equal(
                np.sum([v, w], axis=0), np.array(a, dtype=int) + 255
            )

    def test_tiled(self):
        mask = np.zeros((847, 1617))
        for (a, b, c, d), outer in tiles((1617, 847)):
            mask[b:d, a:c] += 1
        self.assertTrue((mask == 1).all())
        self.assertEqual(
            local_words(
                [["hello", [100, 100, 500, 600], "clear"]],
                (40, 80, 140, 180),
                (40, 80, 140, 180),
            )[0]["box"],
            [50, 90, 90, 140],
        )

    def test_scale_and_exports(self):
        v = dict(
            origin_px=[0, 100],
            origin_source="p",
            status="dimensioned",
            x=[
                dict(px=[0, 100], mm=500, source="x"),
                dict(px=[2, 32], mm=150, source="x2"),
            ],
            y=[
                dict(px=[0, 100], mm=500, source="y"),
                dict(px=[1, 21], mm=100, source="y2"),
            ],
        )
        region = [0, 0, 100, 100]
        reg = calibrate(v, region)
        self.assertEqual(reg["mm_per_px"], [5, 5])
        v["y"][1]["mm"] = 112
        with self.assertRaises(ValueError):
            calibrate(v, region)
        v["y"][1]["mm"] = 100
        v["x"][1] = v["x"][0]
        with self.assertRaises(ValueError):
            calibrate(v, region)
        im = Image.new("RGB", (100, 100), "white")
        ImageDraw.Draw(im).rectangle((10, 10, 90, 90), outline="black", width=1)
        info, views, svg, dxf = build(im, region, scale=reg)
        self.assertEqual(4, len(info["lines"]))
        self.assertIn("$INSUNITS\n70\n4", dxf)
        self.assertEqual(4, svg.count("<line"))
        self.assertEqual(1, info["metrics"]["all"]["precision"])

    def test_image_repair(self):
        im = Image.new("RGB", (100, 100), "white")
        ImageDraw.Draw(im).rectangle((5, 5, 90, 90), outline="black")
        ImageDraw.Draw(im).line((19, 45, 23, 45), fill="black")
        calls = []

        async def fake(role, prompt, images):
            self.assertTrue(images)
            calls.append(role)
            if role == "Sheet index":
                return {
                    "regions": [
                        dict(name="detail", kind="drawing", box=[0, 0, 1000, 1000])
                    ]
                }
            if role == "Transcription":
                return dict(no_text=True, words=[])
            if role == "Seam inspector":
                first = calls.count(role) == 1
                return dict(
                    accept=not first,
                    repair="short_run" if first else "none",
                    **counted_box(),
                    quadrants=dict.fromkeys(["NW", "NE", "SW", "SE"], "edge"),
                    features="orthogonal",
                    findings=["retry"] if first else [],
                    run=5,
                )
            if role == "Registration":
                return dict(status="unscaled", reason="diagram")
            raise AssertionError(role)

        store = {}
        assets = {}
        asyncio.run(read_sheet(fake, im, "a", store, assets))
        self.assertEqual(calls.count("Seam inspector"), 2)
        self.assertIn(b"$INSUNITS\n70\n0", assets["a/r0.dxf"])

    def test_no_paper_over_failure(self):
        im = Image.new("RGB", (100, 100), "white")

        async def fake(role, prompt, images):
            if role == "Sheet index":
                return {
                    "regions": [
                        dict(name="empty", kind="drawing", box=[0, 0, 1000, 1000])
                    ]
                }
            if role == "Transcription":
                return dict(no_text=True, words=[])
            return dict(
                accept=True,
                **counted_box(),
                features="unknown",
                quadrants=dict.fromkeys(["NW", "NE", "SW", "SE"], "clear"),
                findings=[],
            )

        with self.assertRaises(ValueError):
            asyncio.run(read_sheet(fake, im, "s", {}, {}))


class Solids(unittest.TestCase):
    def test_touch_and_overlap(self):
        a = dict(name="a", id="1", lo=[0, 0, 0], hi=[10, 10, 50], box=True)
        b = dict(name="b", id="2", lo=[10, 0, 20], hi=[20, 10, 30], box=True)
        spec = {
            "schema": "IFC4",
            "mm_per_unit": 1,
            "groups": {"parts": dict(pattern=".", network=True, count=2, source="doc")},
        }

        def run():
            return inspect(
                dict(items=[a, b], schema="IFC4", mm_per_unit=1, validation=[]), spec
            )

        self.assertEqual(0, run()["issue_count"])
        b["lo"][0] -= 0.15
        self.assertIn(["overlap", "a", "b", 0.15], run()["issues"])
        b["lo"][0] = 10.05
        self.assertEqual(2, len(components([a, b])))
        self.assertEqual("disconnected", run()["issues"][0][0])


if __name__ == "__main__":
    unittest.main()
