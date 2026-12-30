"""Protocol exercise with a scripted localhost model and in-memory task container.
No credentials, project files, cost, remote calls or production score.
"""

import base64
import io
import json
import os
import threading
import unittest
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

import taskbridge
from fixture_seam import counted_box
from PIL import Image, ImageDraw
from reader import js
from serve import solve
from websockets.asyncio.client import connect
from websockets.asyncio.server import serve


class Dummy(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        try:
            assert self.path == "/v1/chat/completions"
            assert data["model"] == "mock-visual"
            assert len(data["messages"]) == 2
            system, user = data["messages"]
            key = system["content"].split("packet is ")[1].split(". ")[0]
            k = self.server.calls[key]
            self.server.calls[key] += 1
            prompt = user["content"][0]["text"]
            packet = {
                "summary": "verified",
                "facts": [dict(source="task", locator="clause 1", value="12")],
                "work": {"evidence": "12"},
                "open": [],
            }
            answer = {"action": "finish", "packet": packet}
            if key == "Lead":
                answer = dict(
                    outputs=[{"path": "out/result.txt", "type": "file"}],
                    drawings=[dict(path="sketch.png", page=1)],
                    requirements={"Q": "report size"},
                    jobs=[
                        dict(id="alpha", scope="plan", needs=[]),
                        dict(id="beta", scope="independent check", needs=[]),
                    ],
                )
            elif key in (
                "Sheet index",
                "Transcription",
                "Seam inspector",
                "Registration",
            ):
                assert user["content"][1]["image_url"]["url"].startswith(
                    "data:image/png;base64,"
                )
                if key == "Sheet index":
                    answer = dict(
                        regions=[
                            dict(kind="drawing", name="outline", box=[0, 0, 1000, 1000])
                        ]
                    )
                if key == "Transcription":
                    answer = dict(words=[], no_text=True)
                if key == "Seam inspector":
                    assert len(user["content"]) == 3
                    answer = dict(
                        accept=True,
                        **counted_box(),
                        findings=[],
                        quadrants=dict.fromkeys(["NW", "NE", "SW", "SE"], "outline"),
                        features="box",
                    )
                if key == "Registration":
                    answer = {
                        "status": "unscaled",
                        "reason": "no dimensions on diagram",
                    }
            else:
                h = json.loads(prompt.splitlines()[-1])
                if key == "Foundation":
                    if k == 0:
                        answer = dict(action="record", key="sheet/1/r0")
                    elif k == 1:
                        answer = dict(action="record", key="sheet/1/t0")
                    else:
                        packet.update(
                            counts=[], interfaces={}, reviewed=["sheet/1"], conflicts=[]
                        )
                elif key.startswith("Trade"):
                    assert not any(x.startswith("trade/") for x in h["records"])
                    if k == 0:
                        answer = dict(
                            action="record", key="foundation", memo="memo for " + key
                        )
                    else:
                        assert h["private_memo"] == "memo for " + key
                        packet["summary"] = key + " checked"
                elif key == "Assembly":
                    # First try an unauthorized premature completion.
                    if k == 0:
                        answer = dict(action="finish", packet={"message": "done"})
                    elif k in (1, 2, 3, 6, 7, 8):
                        if k == 1:
                            assert "rejected" in h["latest_result"]
                        answer = dict(
                            action="record",
                            key=["foundation", "trade/alpha", "trade/beta"][
                                (k - 1) % 5
                            ],
                        )
                    elif k in (4, 9):
                        answer = dict(
                            action="write",
                            path="out/result.txt",
                            text="11" if k == 4 else "12",
                        )
                    else:
                        answer = dict(
                            action="finish", packet={"message": "Result issued"}
                        )
                elif key == "Independent checker":
                    assert "trade/alpha" not in h["records"]
                    if k % 2 == 0:
                        answer = dict(action="read", path="out/result.txt")
                    else:
                        value = h["latest_result"]["value"]["text"]
                        assert value == ("11" if k == 1 else "12")
                        answer["packet"] = dict(
                            digest=h["assignment"]["digest"],
                            decision="repair" if k == 1 else "pass",
                            checks={
                                "Q": {
                                    "method": "reopen",
                                    "evidence": value,
                                    "pass": value == "12",
                                }
                            },
                            owner="assembly",
                            issues=["wrong total"] if k == 1 else [],
                        )
                else:
                    raise ValueError(key)
            d = dict(
                choices=[dict(finish_reason="stop", message=dict(content=js(answer)))],
                usage=dict(prompt_tokens=50, completion_tokens=15),
            )
            body = js(d).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except Exception as e:
            self.server.errors.append(str(e))
            self.send_error(403)


class Protocol(unittest.IsolatedAsyncioTestCase):
    async def test_roundtrip(self):
        api = ThreadingHTTPServer(("127.0.0.1", 0), Dummy)
        api.calls = Counter()
        api.errors = []
        threading.Thread(target=api.serve_forever, daemon=True).start()
        self.addCleanup(api.server_close)
        self.addCleanup(api.shutdown)
        im = Image.new("RGB", (80, 80), "white")
        ImageDraw.Draw(im).rectangle((6, 6, 72, 72), outline="black")
        stream = io.BytesIO()
        im.save(stream, "PNG")
        fs = {"/app/sketch.png": stream.getvalue()}
        env = dict(
            MODEL_API_KEY="local-only",
            MODEL_NAME="mock-visual",
            MODEL_BASE_URL="http://127.0.0.1:" + str(api.server_port) + "/v1",
        )
        writes = []
        usage = 0

        async def link(ws):
            await taskbridge._session(ws, solve)

        with patch.dict(os.environ, env):
            async with serve(link, "127.0.0.1", 0) as server:
                async with connect(
                    "ws://127.0.0.1:" + str(server.sockets[0].getsockname()[1])
                ) as ws:
                    await ws.send(
                        js(
                            dict(
                                type="task",
                                instruction="Report 12 in out/result.txt. Inspect sketch.png.",
                                workdir="/app",
                                limits={"agent_timeout_sec": 600},
                            )
                        )
                    )
                    async for raw in ws:
                        a = json.loads(raw)
                        kind = a["type"]
                        if kind == "log":
                            continue
                        if kind == "usage":
                            usage += 1
                            continue
                        if kind == "done":
                            self.assertEqual(
                                a["final_message"],
                                "Result issued",
                                str((api.errors, api.calls)),
                            )
                            break
                        r = dict(type="result", id=a["id"], ok=True)
                        if kind == "exec":
                            r.update(
                                exit_code=0,
                                output="sketch.png\n"
                                if a["command"].startswith("find")
                                else "",
                            )
                        elif kind == "read_file":
                            r.update(
                                content_b64=base64.b64encode(fs[a["path"]]).decode()
                            )
                        elif kind == "write_file":
                            data = base64.b64decode(a["content_b64"])
                            fs[a["path"]] = data
                            if a["path"].startswith("/app/"):
                                writes.append(data)
                            r.update(size=len(data))
                        else:
                            self.fail(kind)
                        await ws.send(js(r))
        self.assertEqual(writes, [b"12"])
        self.assertEqual(api.calls["Independent checker"], 4)
        self.assertEqual(usage, sum(api.calls.values()))
        self.assertFalse(api.errors)
        print("Scripted model", usage, "calls, verified publication", len(writes))


if __name__ == "__main__":
    unittest.main()
