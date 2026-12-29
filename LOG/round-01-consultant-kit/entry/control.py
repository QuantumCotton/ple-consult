"""The scheduler owns authority. Model prose never moves a job between states."""

import re

from reader import check, js, sha


def validate_plan(p):
    jobs = p["jobs"]
    check(
        isinstance(jobs, list) and 1 <= len(jobs) <= 14,
        "Need 1 to 14 explicit assignments",
    )
    check(isinstance(p["outputs"], list), "List files or use [] when message only")
    check(isinstance(p["drawings"], list), "Declare drawings, empty if none")
    check(
        len(set(x["path"] for x in p["outputs"])) == len(p["outputs"]),
        "Duplicate destinations",
    )
    for out in p["outputs"]:
        check(
            out["type"] in ("ifc_script", "ifc", "file", "script") and out["path"],
            "Unknown output type",
        )
        check(
            out["type"] != "script" or out.get("test_args") is not None,
            "Script needs test arguments",
        )
        if out["path"].endswith(".ifc"):
            check(out["type"] == "ifc", "IFC requires read-back")
        if out["path"].endswith(".py"):
            check(out["type"] in ("script", "ifc_script"), "Executable requires a test")
    check(
        isinstance(p["requirements"], dict)
        and p["requirements"]
        and all(p["requirements"].values()),
        "No acceptance contract",
    )
    seen = set()
    for j in jobs:
        check(
            re.fullmatch("[a-z][a-z0-9_-]{0,38}", j["id"])
            and j["id"] not in seen
            and j["id"] not in ("foundation", "assembly"),
            "Invalid job ID",
        )
        check(
            j["scope"] and isinstance(j["needs"], list) and set(j["needs"]) <= seen,
            "Order jobs after their dependencies",
        )
        seen.add(j["id"])
    for d in p["drawings"]:
        check(
            d["path"] and isinstance(d["page"], int) and d["page"] > 0,
            "Page numbers start at one",
        )
    check(
        len({(d["path"], d["page"]) for d in p["drawings"]}) == len(p["drawings"]),
        "Duplicate page",
    )
    return p


def confirm_sources(packet, book):
    check(
        isinstance(packet["summary"], str) and packet["summary"].strip(), "Empty packet"
    )
    check(packet["open"] == [], "Unresolved issue in packet")
    check(
        isinstance(packet["facts"], list) and packet["facts"],
        "Supply facts with citations",
    )
    for f in packet["facts"]:
        check(
            f["source"] in book
            and isinstance(f["locator"], str)
            and f["locator"].strip()
            and str(f["value"]).strip(),
            "Unknown record or missing locator/value",
        )
        if "quote" in f:
            check(
                f["quote"] and f["quote"] in js(book[f["source"]]),
                "Quote not present in source",
            )
    return packet


def reconcile(o):
    check(o.get("conflicts") == [], "Resolve each conflicting reading against a source")
    check(isinstance(o["counts"], list), "Report count tests")
    for row in o["counts"]:
        check(
            row["source"]
            and row["category"]
            and type(row["expected"]) is int
            and type(row["observed"]) is int
            and row["observed"] == row["expected"] >= 0,
            "Count failed",
        )
    return o


class Ledger:
    """Private, per-session immutable snapshots. Dependencies bind a revision at acceptance."""

    def __init__(self, plan):
        self.plan = validate_plan(plan)
        self.rows = {}
        self.state = "assigned"
        self.stage = None
        self.checked = None

    def get(self, k):
        import json

        return json.loads(self.rows[k]["payload"])

    def accept(self, key, payload):
        req = {"foundation": []}
        req.update(
            {
                "trade/" + j["id"]: ["foundation"] + ["trade/" + x for x in j["needs"]]
                for j in self.plan["jobs"]
            }
        )
        if key not in req:
            raise ValueError("Unassigned seat")
        check(all(x in self.rows for x in req[key]), "Accept dependencies first")
        stale = {key}
        for uid in req:
            if stale.intersection(req[uid]):
                stale.add(uid)
        for uid in stale:
            self.rows.pop(uid, None)
        text = js(payload)
        parents = {x: self.rows[x]["sha"] for x in req[key]}
        self.rows[key] = dict(
            payload=text, parents=parents, sha=sha((js(parents) + text).encode())
        )
        self.stage = self.checked = None
        self.state = "working"

    def assemble(self, hashes, message):
        check(len(self.rows) == 1 + len(self.plan["jobs"]), "Missing mandatory handoff")
        check(
            set(hashes) == {v["path"] for v in self.plan["outputs"]},
            "File contract mismatch",
        )
        check(isinstance(message, str) and message.strip(), "Missing final message")
        self.stage = sha(
            js([hashes, message, {k: x["sha"] for k, x in self.rows.items()}]).encode()
        )
        self.checked = None
        self.state = "review"
        return self.stage

    def review(self, receipt, mechanical):
        check(self.state == "review" and self.stage, "Build has not been staged")
        check(
            mechanical and all(r is True for r in mechanical.values()),
            "Mechanical gate rejected the build",
        )
        check(receipt.get("digest") == self.stage, "Stale review")
        check(
            receipt.get("issues") == [] and receipt.get("decision") == "pass",
            "Reviewer requested repair",
        )
        check(
            set(receipt["checks"]) == set(self.plan["requirements"]),
            "Every requirement needs a check",
        )
        for r in receipt["checks"].values():
            check(
                r["pass"] is True and r["evidence"].strip() and r["method"].strip(),
                "No audit evidence",
            )
        self.checked = self.stage
        self.state = "verified"

    def release(self, digest):
        check(
            self.state == "verified" and self.checked == digest == self.stage,
            "No current verification",
        )
        self.state = "released"


def calculate(expression):
    """Numeric literals and arithmetic only. Keep dimensions explicit in the caller."""
    import ast
    import math
    import operator

    check(
        isinstance(expression, str) and len(expression) <= 450,
        "Use a short numeric expression",
    )
    ops = {
        ast.Mult: operator.mul,
        ast.Add: operator.add,
        ast.Div: operator.truediv,
        ast.Sub: operator.sub,
        ast.Pow: operator.pow,
    }

    def number(node):
        if isinstance(node, ast.Constant) and type(node.value) in (float, int):
            v = float(node.value)
        elif isinstance(node, ast.UnaryOp) and isinstance(
            node.op, (ast.UAdd, ast.USub)
        ):
            v = (-1 if isinstance(node.op, ast.USub) else 1) * number(node.operand)
        elif isinstance(node, ast.BinOp) and type(node.op) in ops:
            a, b = number(node.left), number(node.right)
            if isinstance(node.op, ast.Pow):
                check(abs(b) <= 100, "Power too large")
            v = ops[type(node.op)](a, b)
        else:
            raise ValueError("Only literal arithmetic is supported")
        check(type(v) is float and math.isfinite(v), "Require finite real values")
        return v

    try:
        return number(ast.parse(expression, mode="eval").body)
    except (ArithmeticError, SyntaxError, RecursionError) as e:
        raise ValueError("Invalid calculation") from e
