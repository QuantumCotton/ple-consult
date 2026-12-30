"""Deterministic regressions. The test fixtures never enter a competition checkout."""

import asyncio
import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock, patch

import gateway
from fixture_seam import counted_box
from gateway import Halt, Model
from PIL import Image, ImageDraw
from proof import events, recover
from public_probe import Recorder
from reader import js, read_sheet, seam_decision
from serve import Director
from wire import build, render, seam_errors, seam_evidence


def clean(**kw):
    return {
        **counted_box(),
        "accept": True,
        "features": "outline",
        "findings": [],
        "quadrants": dict.fromkeys(["NW", "NE", "SW", "SE"], "outer edge"),
        **kw,
    }


def box():
    im = Image.new("RGB", (130, 100), "white")
    ImageDraw.Draw(im).rectangle((15, 10, 112, 91), outline="black")
    return im


class Checks(TestCase):
    def test_deleting_long_edge_or_inventing_stroke_fails(self):
        im = box()
        r = (0, 0, *im.size)
        info, *_ = build(im, r)
        self.assertFalse(seam_decision(info, clean()))
        for trace in (info["lines"][1:], info["lines"] + [[0, 39, 129, 39, 1]]):
            e = seam_evidence(im, r, trace)
            self.assertTrue(seam_errors(e))
            self.assertTrue(
                seam_decision(
                    dict(info, axis_screen=e),
                    clean(exceptions={"NW": "benign drafting mark " * 4}),
                )
            )

    def test_counts_and_residues_block(self):
        im = box()
        info, *_ = build(im, (0, 0, *im.size))
        v = clean()
        v["critical"]["equipment"]["seen"] = 1
        self.assertTrue(seam_decision(info, v))
        self.assertTrue(
            seam_decision(
                info,
                clean(residue=[dict(q="NW", where="wall", **{"class": "unknown"})]),
            )
        )
        info["metrics"]["SW"]["miss_px"] = 12
        self.assertTrue(seam_decision(info, clean()))

    def test_solid_fill_not_centerline(self):
        im = Image.new("RGB", (270, 140), "white")
        ImageDraw.Draw(im).rectangle(
            (15, 40, 224, 82), fill="#72787a", outline="#111111"
        )
        info, *_ = build(im, (0, 0, *im.size))
        m = render(info["box"], info["lines"])
        self.assertFalse(m[55:68, 28:210].any())
        self.assertGreater(m[40, 18:215].mean(), 0.98)
        self.assertGreater(m[82, 18:215].mean(), 0.98)

    def test_word_box_does_not_cut_long_edge(self):
        im = box()
        info, *_ = build(im, (0, 0, *im.size), [(56, 6, 86, 15)])
        self.assertFalse(seam_errors(info["axis_screen"]))

    def test_usage(self):
        data = json.loads(Path(__file__).with_name("usage.json").read_text())
        self.assertEqual([d["calls"] for d in data], list(range(1, 16)))
        self.assertEqual(
            sum(
                d["usage"]["completion_tokens_details"]["reasoning_tokens"]
                for d in data
            ),
            115090,
        )
        self.assertAlmostEqual(
            sum(d["sec"] for d in data if d["status"] == "finish=length"), 590.1
        )


class FakeSession:
    def __init__(self):
        self.workdir = "/app"
        self.mcp_servers = []
        self.instruction = json.loads(
            Path(__file__).with_name("smoke_prompt.json").read_text()
        )
        self.files = {}
        self.usage = AsyncMock()

    def time_left(self):
        return 599

    async def exec(self, cmd, timeout_sec):
        return {"exit_code": 0, "output": ""}

    async def write_file(self, name, data):
        self.files[name] = data

    async def read_file(self, name):
        return self.files[name]


class ShortPath(IsolatedAsyncioTestCase):
    async def simulate(self, s, wrong=False, approve=True):
        roles = []
        path, line = Director(s, object()).literal_contract()

        async def ask(role, prompt, images=()):
            roles.append(role)
            if role == "Text producer":
                return {
                    "eligible": True,
                    "path": path,
                    "text": "other" if wrong else line + "\n",
                    "message": "done",
                }
            self.assertEqual(role, "Text checker")
            self.assertFalse(any(k.startswith("/app") for k in s.files))
            evidence = json.loads(prompt.splitlines()[-1])
            self.assertEqual(evidence["text"], line + "\n")
            return {
                "digest": evidence["digest"],
                "pass": approve,
                "evidence": "matches task",
                "issues": [],
            }

        ask.stage = lambda f: None
        d = Director(s, ask)
        out = await d.process()
        self.assertEqual(roles, ["Text producer", "Text checker"])
        self.assertEqual(out, "done")
        self.assertEqual(
            {k: v for k, v in s.files.items() if k.startswith("/app")},
            {"/app/" + path: (line + "\n").encode()},
        )

    async def test_exact_599_second_prompt_and_alternate_content(self):
        await self.simulate(FakeSession())
        s = FakeSession()
        s.instruction = (
            "Save in report.md a single literal line:\n\nBore 1287 mm\n\nReply done."
        )
        await self.simulate(s)

    async def test_bad_draft_and_failed_review_no_publication(self):
        for wrong, ok in ((True, True), (False, False)):
            s = FakeSession()
            with self.assertRaises(ValueError):
                await self.simulate(s, wrong, ok)
            self.assertFalse(any(k.startswith("/app") for k in s.files))

    async def test_real_inputs_never_take_shortcut(self):
        d = Director(FakeSession(), object())
        d.d.inventory["drawing.png"] = "/app/drawing.png"
        self.assertIsNone(d.literal_contract())
        d.d.inventory = {}
        d.s.mcp_servers = [{"url": "unused"}]
        self.assertIsNone(d.literal_contract())


class Reader(IsolatedAsyncioTestCase):
    async def test_batched_tiles_and_regions(self):
        im = Image.new("RGB", (1600, 1100), "white")
        draw = ImageDraw.Draw(im)
        for i in range(2):
            draw.rectangle((i * 800 + 10, 30, i * 800 + 720, 1070), outline="black")
        calls = []

        async def ask(role, prompt, images=()):
            calls.append(role)
            if role == "Sheet index":
                return {
                    "regions": [
                        dict(name="left", kind="drawing", box=[0, 0, 500, 1000]),
                        dict(name="right", kind="detail", box=[500, 0, 1000, 1000]),
                        dict(name="caption", kind="notes", box=[20, 20, 120, 80]),
                    ]
                }
            if role == "Transcription":
                self.assertEqual(len(images), 2)
                ids = json.loads(prompt.rsplit("IDs: ", 1)[1])
                return {"items": {k: dict(no_text=True, words=[]) for k in ids}}
            if role == "Second reader":
                return dict(rows=["test caption"], unresolved=[])
            if role == "Seam inspector":
                self.assertEqual(len(images), 4)
                return {"items": {k: clean() for k in ["sheet/1/r0", "sheet/1/r1"]}}
            if role == "Registration":
                return {
                    "items": {
                        k: dict(status="unscaled", reason="diagram")
                        for k in ["sheet/1/r0", "sheet/1/r1"]
                    }
                }
            raise AssertionError(role)

        book, assets = {}, {}
        await read_sheet(ask, im, "sheet/1", book, assets)
        self.assertEqual(len(calls), 6)
        self.assertEqual(len(assets), 6)
        self.assertEqual(len(book["sheet/1"]["tiles"]), 4)

    async def test_public_replay_after_rejection_or_timeout(self):
        for interrupted in (False, True):
            log = []
            recorder = Recorder(log.append)
            im = box()

            async def ask(role, prompt, images=()):
                if role == "Sheet index":
                    return {
                        "regions": [
                            dict(name="plot", kind="drawing", box=[0, 0, 1000, 1000])
                        ]
                    }
                if role == "Transcription":
                    return dict(words=[], no_text=True)
                if role == "Seam inspector":
                    if interrupted:
                        raise Halt("interrupted")
                    return clean(
                        accept=False, findings=["unresolved mark"], repair="short_run"
                    )
                raise AssertionError(role)

            with self.assertRaises((ValueError, Halt)):
                await read_sheet(ask, im, "sheet/1", {}, {}, recorder.capture)
            recorder.finish()
            with TemporaryDirectory() as d:
                t = Path(d)
                im.save(t / "sheet.png")
                (t / "serve.log").write_text("\n".join(log))
                root, idx = recover(t / "serve.log", [t / "sheet.png"], t)
                self.assertEqual(len(idx), 1 if interrupted else 2)
                first = root / idx[0]["path"]
                self.assertEqual(
                    idx[0]["status"], "prepared" if interrupted else "rejected"
                )
                for f in (
                    "overlay.png",
                    "split.png",
                    "swap.png",
                    "quarters.png",
                    "inverse.png",
                    "residual.png",
                    "wire.svg",
                    "wire.dxf",
                    "source.png",
                    "masked.png",
                    "decision.json",
                ):
                    self.assertGreater((first / f).stat().st_size, 1)
                with self.assertRaises(ValueError):
                    events("\n".join(log[:-1]))
                im.putpixel((10, 10), (2, 2, 2))
                im.save(t / "other.png")
                with self.assertRaises(ValueError):
                    recover(t / "serve.log", [t / "other.png"], t / "other")


class Network(IsolatedAsyncioTestCase):
    def model(self):
        with patch.dict(
            gateway.os.environ,
            {
                "MODEL_API_KEY": "example",
                "MODEL_NAME": "glm-5.3-flash",
                "MODEL_BASE_URL": "http://127.0.0.1:3001/v1",
            },
        ):
            return Model(FakeSession())

    async def test_cap_and_immediate_truncation_retry(self):
        m = self.model()
        records = []
        m.trace = records.append
        for reason, body in [("stop", ""), ("length", "{}")]:
            req = []

            async def post(url, headers, json):
                req.append(copy.deepcopy(json))
                first = len(req) == 1
                result = {
                    "finish_reason": reason if first else "stop",
                    "message": {"content": body if first else '{"words":[]}'},
                }
                return NS(
                    status_code=200,
                    json=lambda: {
                        "choices": [result],
                        "usage": {"completion_tokens": 220, "prompt_tokens": 40},
                    },
                )

            with (
                patch.object(gateway.httpx.AsyncClient, "post", side_effect=post),
                patch.object(asyncio, "sleep", new_callable=AsyncMock) as wait,
            ):
                self.assertEqual(await m("Seam inspector", "test"), {"words": []})
                wait.assert_not_called()
            self.assertEqual(len(req), 2)
            self.assertEqual(req[0]["max_tokens"], 32768)
            self.assertEqual(req[0]["reasoning_effort"], "low")
            self.assertIn(
                "Answer in content", req[1]["messages"][-1]["content"][0]["text"]
            )
        self.assertEqual(m.used, 1040)
        self.assertEqual(len(records), 4)
        self.assertNotIn("Answer in content", js(records))
        self.assertEqual(
            gateway.settings("gemini-3.8-flash", "Transcription")["max_tokens"], 32768
        )
        self.assertEqual(
            gateway.settings("gemini-3.8-flash", "Assembly")["reasoning_effort"], "high"
        )
        self.assertNotIn("reasoning_effort", gateway.settings("fixture", "Assembly"))

    async def test_double_empty_stops(self):
        m = self.model()
        r = NS(
            status_code=200,
            json=lambda: {
                "choices": [dict(message=dict(content=None), finish_reason="length")],
                "usage": {"completion_tokens": 13000, "prompt_tokens": 123},
            },
        )
        with patch.object(gateway.httpx.AsyncClient, "post", return_value=r):
            with self.assertRaises(Halt):
                await m("Transcription", "test")
        self.assertEqual(m.calls, 2)
        self.assertEqual(m.used, 26246)

    async def test_sheet_and_task_guards(self):
        m = self.model()
        m.duration = 21600
        m.deadline = m.started + 21525
        m.begin_read(7)
        m.next_sheet()
        self.assertEqual(m.local_cap, 90000)
        self.assertLessEqual(m.cut - m.started, 1001)
        self.assertLessEqual(m.read_deadline - m.started, 7201)
        m.calls = 8
        with self.assertRaises(Halt):
            await m("Sheet index", "test")
        m.next_sheet()
        self.assertEqual(m.local_calls, 16)
        m.used = m.local_cap
        with self.assertRaises(Halt):
            await m("Registration", "test")
        m.stage(0.63)
        self.assertEqual(m.local_calls, 300)
        self.assertEqual(m.local_cap, 1800000)
