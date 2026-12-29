"""Read and write through the protocol. Keep scratch work separate from deliverables."""

import json
import posixpath
import re
import secrets
import shlex
from pathlib import Path
from pathlib import PurePosixPath as P

import papers
import taskbridge
from reader import check, js, sha

q = shlex.quote
FORBID = re.compile(
    r"(^|/)(?:\.git|artifacts|tests?|grader|evaluation|evaluator|reference_answers|answer_key)(/|$)",
    re.I,
)


class Desk:
    def __init__(self, s):
        self.s = s
        self.wd = s.workdir
        self.tmp = "/tmp/coord-" + secrets.token_hex(8)
        self.stage = self.tmp + "/work"
        self.clients = {}
        self.inventory = {}
        self.assets = {}
        self.files = {}
        self.original = {}
        self.candidates = {}
        self.seen = set()

    def path(self, p):
        check(
            isinstance(p, str)
            and p
            and not FORBID.search(p)
            and ".." not in P(p).parts,
            "Use an allowed project file",
        )
        result = posixpath.normpath(posixpath.join(self.wd, p))
        check(
            result.startswith("/")
            and not result.startswith("//")
            and not FORBID.search(result),
            "Bad path",
        )
        approved = any(
            result.startswith(root.rstrip("/") + "/")
            for root in (self.wd, "/app", "/filesystem")
            if root != "/"
        )
        check(approved or result in self.s.instruction, "Path outside project")
        return result

    async def exec(self, cmd, timeout=120):
        r = await self.s.exec(cmd, timeout_sec=timeout)
        if r.get("timed_out") or r.get("exit_code") != 0:
            raise ValueError("Execution failed. " + r.get("output", "")[-1800:])
        return r["output"]

    async def start(self):
        await self.exec("mkdir -p " + q(self.stage))
        # This is an inventory of the assigned project only. No task identifiers.
        cmd = """find . -maxdepth 6 \\( -name '.*' ! -name . -o -name artifacts -o -name tests -o -name evaluator -o -name grader -o -name reference_answers \\) -prune -o -type f -printf '%P\\n' | LC_ALL=C sort | head -n 1500"""
        files = (await self.exec(cmd) if self.wd != "/" else "").splitlines()
        for p in files:
            if p and not FORBID.search(p):
                self.inventory[p] = self.path(p)
        for j, m in enumerate(self.s.mcp_servers):
            server = taskbridge.MCPClient(self.s, m["url"])
            await server.initialize()
            for t in await server.list_tools():
                label = str(j) + "/" + t["name"]
                self.clients[label] = (server, t)
        return dict(
            workdir=self.wd, paths=list(self.inventory), tools=list(self.clients)
        )

    async def bytes_at(self, path):
        if not hasattr(self.s, "read_result"):
            return await self.s.read_file(path)
        import base64

        result = await self.s.read_result(path)
        if not result.get("ok"):
            raise ValueError("Cannot open requested file")
        if not result.get("truncated"):
            return base64.b64decode(result["content_b64"])
        n = int(result["size"])
        check(n <= 95 * 1024**2, "Use per-page processing for large documents")
        # Re-read using sequential chunks, each under the protocol limit.
        data = bytearray()
        part = self.tmp + "/slice"
        for offset in range(0, n, 8000000):
            await self.exec(
                "dd if="
                + q(path)
                + " of="
                + q(part)
                + " bs=8000000 count=1 skip="
                + str(offset // 8000000)
                + " status=none"
            )
            block = await self.s.read_file(part)
            check(
                len(block) == min(8000000, n - offset),
                "File changed during chunked read",
            )
            data.extend(block)
        return bytes(data)

    async def data(self, path):
        if path in self.assets:
            return self.assets[path]
        if path in self.candidates:
            self.seen.add(path)
            return self.candidates[path]
        if path in self.files:
            return self.files[path]
        abs_path = self.path(path)
        check(
            abs_path in self.inventory.values() or path in self.s.instruction,
            "Use inventory or an explicit source",
        )
        blob = await self.bytes_at(abs_path)
        if len(blob) < 6000000 and len(self.files) < 36:
            self.files[path] = blob
        return blob

    async def run_python(self, text, timeout=180):
        check(isinstance(text, str) and len(text) < 80000, "Split large commands")
        check(
            not re.search(
                r"(?i)(/tests/|/grader|evaluate_submission|/artifacts/|\.git/|https?://|\bsocket\b|\brequests\b)",
                text,
            ),
            "Use only task project inputs and local tools",
        )
        path = self.tmp + "/buildstep.py"
        await self.s.write_file(path, text)
        return await self.exec(f"cd {q(self.stage)} && python3 {q(path)}", timeout)

    async def stage_for(self, plan):
        self.paths = {
            v["path"]: self.stage + "/item" + str(i) + P(v["path"]).suffix
            for i, v in enumerate(plan["outputs"])
        }
        for name in self.paths:
            dest = self.path(name)
            if dest in self.inventory.values():
                self.original[name] = sha(await self.bytes_at(dest))
        for name, data in self.assets.items():
            f = self.tmp + "/wires/" + name
            await self.exec("mkdir -p " + q(posixpath.dirname(f)))
            await self.s.write_file(f, data)
        return dict(
            staged=self.paths,
            wire_dir=self.tmp + "/wires",
            cwd=self.stage,
            inputs=self.wd,
        )

    async def check(self, plan, rules):
        self.candidates = {}
        self.seen = set()
        checks = {"all_files_reopened": True}
        notes = {}
        for n, out in enumerate(plan["outputs"]):
            key = out["path"]
            path = self.paths[key]
            raw = await self.bytes_at(path)
            check(
                raw and sha(raw) != self.original.get(key),
                "Empty output or unchanged starter",
            )
            self.candidates[key] = raw
            msg = papers.inspect(raw, key)
            notes[key] = dict(bytes=len(raw), digest=sha(raw), preview=msg[:1300])
            if out["type"] in ("ifc_script", "script", "ifc"):
                folder = self.tmp + "/isolate-" + secrets.token_hex(5)
                await self.exec("mkdir " + q(folder))
                model = folder + "/result.ifc"
                if out["type"] != "ifc":
                    script = folder + "/candidate.py"
                    await self.s.write_file(script, raw)
                    args = [model] if out["type"] == "ifc_script" else out["test_args"]
                    check(
                        isinstance(args, list)
                        and all(isinstance(x, str) for x in args),
                        "Test arguments must be strings",
                    )
                    # No harness modules or project cwd in sys.path.
                    cmd = (
                        "cd "
                        + q(folder)
                        + " && python3 -I candidate.py "
                        + " ".join(q(x) for x in args)
                    )
                    notes[key]["isolated"] = (await self.exec(cmd, 300))[-600:]
                else:
                    await self.s.write_file(model, raw)
                if out["type"] in ("ifc", "ifc_script"):
                    check(rules and rules.get("groups"), "Missing IFC contract")
                    await self.s.write_file(
                        folder + "/readback.py",
                        Path(__file__).with_name("solid.py").read_bytes(),
                    )
                    await self.s.write_file(folder + "/contract.json", js(rules))
                    report = await self.exec(
                        "cd "
                        + q(folder)
                        + " && python3 -I readback.py result.ifc contract.json",
                        360,
                    )
                    notes[key]["readback"] = json.loads(report.strip().splitlines()[-1])
                    checks[key] = notes[key]["readback"]["issue_count"] == 0
        return checks, notes

    async def publish(self):
        # Publish only the immutable, approved bytes, and read them back.
        for name, raw in self.candidates.items():
            dest = self.path(name)
            await self.exec("mkdir -p " + q(posixpath.dirname(dest)))
            await self.s.write_file(dest, raw)
            check(sha(await self.bytes_at(dest)) == sha(raw), "Published file mismatch")

    async def cleanup(self):
        if re.fullmatch("/tmp/coord-[0-9a-f]{16}", self.tmp):
            await self.exec("rm -rf -- " + q(self.tmp))
