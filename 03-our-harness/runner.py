#!/usr/bin/env python3
"""Org runner for the full run — the PROVEN local_org.py core with:
   - --ws honored (works inside the driver's per-task workspace)
   - --max-rounds honored
   - env-var key priority (zai1 fresh key)
   - deliverable-driven kickoff (Save it as <path> from instruction.md)
   - stall guard: 30 no-write rounds -> nudge; 30 more -> move on
"""
import json, os, re, subprocess, sys, threading, time

# ROUND WATCHDOG: if a single API call hangs past 600s (dead-socket edge the SDK
# timeout misses), kill the process — the refire watchdog resumes from checkpoint.
def _round_watchdog():
    while True:
        time.sleep(30)
        if ROUND_START[0] and time.time() - ROUND_START[0] > 600:
            print(f"[watchdog] round hung {int(time.time()-ROUND_START[0])}s — killing for resume", flush=True)
            os._exit(3)
ROUND_START = [0.0]
threading.Thread(target=_round_watchdog, daemon=True).start()

import openai

WD = os.getcwd()
KEY = os.environ.get("ZAI2_API_KEY")
if not KEY:
    for line in open("/home/examrun/ple-clean/.runkey2"):
        if line.startswith("ZAI2_API_KEY="):
            KEY = line.split("=", 1)[1].strip()
            break

client = openai.OpenAI(
    api_key=KEY,
    base_url="https://api.z.ai/api/coding/paas/v4",
    timeout=120,
    max_retries=8,
)

PROMPTS = "/home/examrun/ple-clean/harness-v2"

TOOLS = [{"type": "function", "function": {
    "name": "bash",
    "description": "Run a bash command in the workdir (no time limit)",
    "parameters": {"type": "object", "properties": {
        "command": {"type": "string"}}, "required": ["command"]}}}]


def load(name):
    txt = open(f"{PROMPTS}/{name}").read()
    return txt.replace("{", "{{").replace("}", "}}").replace("{{workdir}}", "{workdir}")


PROMPT_MAP = {
    "EL-JEFE": "SYSTEM-EL-JEFE.md",
    "SLIM": "SYSTEM-SLIM.md",
    "FOUNDATION": "SYSTEM-SLIM.md",
    "CRYSTAL": "SYSTEM-CRYSTAL.md",
    "VERIFIER": "SYSTEM-CRYSTAL.md",
    "DOC": "SYSTEM-DOC.md",
}


def agent_system(key):
    key = key.strip().upper().replace("_", "-")
    if key in PROMPT_MAP:
        return key, load(PROMPT_MAP[key]).format(workdir=WD)
    if key.startswith("TRADE"):
        # the brief carries {TRADE}; the loader already escaped every other brace
        return key, load("SYSTEM-TRADE.md").replace("{TRADE}", key.split(":", 1)[-1].strip())
    return None


def run_bash(cmd):
    # fair-play guard: the harness NEVER reads grader/reference material at runtime
    if re.search(r"tasks-clean|tests/evaluator|grader_wheels|GOLD-RUN|/tests/canary|ple-clean/grade|frontier_eval|evaluate_submission|reference/", cmd or "", re.I):
        return ("BLOCKED by fair-play guard: reading grader/evaluator/reference material is "
                "not allowed. Work only from the task's own files in the workspace.")
    r = subprocess.run(["bash", "-c", cmd], cwd=WD, capture_output=True,
                       text=True, timeout=1200)
    out = (r.stdout or "") + (r.stderr or "")
    out = _redact(out)
    return out[-6000:] if len(out) > 6000 else out


_SECRET = re.compile(
    r"(?i)((?:zai2?|openai|openrouter|anthropic|google|hf|github)[_a-z0-9]*?(?:api[_-]?key|token|secret)\s*[=:]\s*)"
    r"[A-Za-z0-9._\-]{12,}")
_BEARER = re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-]{12,}")


def _redact(text):
    """A key printed by ANY command never reaches the model, the log, or an
    archive. The run key lives in this environment on purpose (the agent's
    eyes need it); this keeps it from ever being read back out."""
    text = _SECRET.sub(r"\1<REDACTED>", text or "")
    return _BEARER.sub(r"\1<REDACTED>", text)


DONE_RE = re.compile(
    r"task (is )?(complete|done|closed|finished)"
    r"|deliverables? (verified|intact|complete|present)"
    r"|nothing remains to execute|closed and complete|final closure", re.I)


def declares_done(text):
    return bool(DONE_RE.search(text or ""))


def deliverable_exists():
    # any non-empty file in output/ OR the instruction's named deliverable anywhere in ws
    outdir = f"{WD}/output"
    if os.path.isdir(outdir):
        for p in os.listdir(outdir):
            fp = os.path.join(outdir, p)
            if os.path.isfile(fp) and os.path.getsize(fp) > 0:
                return True
    instr = f"{WD}/instruction.md"
    if os.path.exists(instr):
        mm = re.search(r"[Ss]ave (?:it |the file )?as\s+`?([^\s`]+)`?",
                       open(instr).read())
        if mm:
            base = os.path.basename(mm.group(1).rstrip(".,;:)"))
            for root, _, files in os.walk(WD):
                if base in files:
                    return True
    return False


def deliverable_path(wd):
    """The script the task asks for. Instructions name it in several ways —
    'Save it as X', 'a script at X', 'write X' — so read the instruction for
    any named .py path first. Only if it names none, fall back to output/."""
    instr = os.path.join(wd, "instruction.md")
    if os.path.exists(instr):
        text = open(instr, errors="ignore").read()
        cands = re.findall(r"`?((?:\.{1,2}/)?[\w./-]+\.py)`?", text)
        cands += re.findall(r"(?i)(?:save (?:it |the file )?as|at|to|write[s]?)\s+`?([^\s`]+\.py)", text)
        seen = []
        for c in cands:
            if c not in seen:
                seen.append(c)
        # prefer the one that is a DELIVERABLE: exists, and is the most-named in the text
        existing = [c for c in seen if os.path.exists(os.path.join(wd, c))]
        if existing:
            return os.path.join(wd, max(existing, key=lambda c: (text.count(c), c.count("solution") * 10)))
    outdir = os.path.join(wd, "output")
    if os.path.isdir(outdir):
        pys = [fn for fn in sorted(os.listdir(outdir))
               if fn.endswith(".py") and os.path.isfile(os.path.join(outdir, fn))]
        if pys:
            # the entry-point: the one that writes a model / has a __main__ guard, else solution.py, else first
            def score(fn):
                s = open(os.path.join(outdir, fn), errors="ignore").read()
                return ("__main__" in s, "solution" in fn, "ifcopenshell" in s)
            return os.path.join(outdir, max(pys, key=score))
    return None


WORKSPACE_IMPORT = re.compile(
    r"^\s*(?:from|import)\s+(sheetkit[\w.]*|tools[\w.]*|state[\w.]*|trades[\w.]*|proof[\w.]*|"
    r"foundation|slim_build|mech_build|elec_build|telecom_build|[\w]+_build)\b", re.M)


def standalone_ok(wd, messages, fails, statef, cur_key):
    """THE STANDALONE GATE. The deliverable is graded ALONE, in an empty folder.
    If it imports anything from this workspace it crashes there and scores 0.0
    before building a single element (a real result: 'No module named sheetkit').
    Returns True when the deliverable is self-contained; otherwise sends ONE
    pointed correction back to the org and returns False. After 3 failures it
    stops correcting and lets the run end — labelled NOT clean."""
    path = deliverable_path(wd)
    if not path or not path.endswith(".py"):
        return True
    bad = sorted(set(WORKSPACE_IMPORT.findall(open(path, errors="ignore").read())))
    bad = [b for b in bad if b]
    if not bad:
        print("[standalone-gate] PASS — deliverable imports nothing from the workspace", flush=True)
        return True
    fails[0] += 1
    print("[standalone-gate] FAIL — %s imports %s (attempt %d)" % (
        os.path.basename(path), ", ".join(bad), fails[0]), flush=True)
    if fails[0] > 3:
        print("[standalone-gate] still not standalone after 3 corrections — ending, NOT clean", flush=True)
        return True
    messages.append({"role": "user", "content": (
        "STANDALONE GATE FAILED. %s imports %s. The deliverable is run ALONE in an empty folder — "
        "nothing from this workspace exists there. It crashes before it builds anything and grades "
        "0.0 ERR_EXEC. Fix the deliverable itself: remove those imports, and copy in as plain "
        "functions any helper it needs. Then PROVE it: `rm -rf /tmp/alone && mkdir -p /tmp/alone && "
        "cp %s /tmp/alone/ && cd /tmp/alone && /usr/bin/python3 %s /tmp/alone/model.ifc` must exit 0 "
        "and write the model. Then say the task is complete." % (
            os.path.basename(path), ", ".join(bad), path, os.path.basename(path)))})
    json.dump({"messages": messages, "current": cur_key}, open(statef, "w"))
    return False


def main():
    ws = None
    if "--ws" in sys.argv:
        ws = sys.argv[sys.argv.index("--ws") + 1]
    if ws:
        global WD
        WD = ws
    max_rounds = 400
    if "--max-rounds" in sys.argv:
        max_rounds = int(sys.argv[sys.argv.index("--max-rounds") + 1])

    statef = f"{WD}/state/convo.json"
    messages = []
    cur_key = "EL-JEFE"
    _, cur_prompt = agent_system("EL-JEFE")
    # CHECKPOINT-RESUME: reload convo + current role if a prior run left state
    import os as _os
    if _os.path.exists(statef):
        try:
            import json as _json
            st = _json.load(open(statef))
            if st.get("messages"):
                messages = st["messages"]
                cur_key = st.get("current", "EL-JEFE")
                _, cur_prompt = agent_system(cur_key)
                print(f"[RESUME] loaded {len(messages)} messages, role={cur_key}", flush=True)
        except Exception as e:
            print(f"[RESUME-FAIL] {e}; starting fresh", flush=True)

    if not messages:
        messages.append({"role": "system", "content": cur_prompt})
        instr = ""
        if os.path.exists(f"{WD}/instruction.md"):
            instr = open(f"{WD}/instruction.md").read()
        laws = ""
        laws_path = f"{WD}/state/LAWS.md"
        if os.path.exists(laws_path):
            laws = open(laws_path).read()
        m = re.search(r"[Ss]ave (?:it |the file )?as\s+`?([^\s`]+)`?", instr)
        method = ""
        mp = f"{WD}/tools/sheetkit/METHOD.md"
        if os.path.exists(mp):
            method = ("\n\nHOW DRAWINGS ARE READ (binding on every agent): tools/sheetkit/METHOD.md — "
                      "ROPE → WORDS → WIRE → PROVE (split, flip, checkerboard A, B) → fix → re-prove → "
                      "NAME → CALIBRATE → RECONCILE → BUILD. Read it before anything else. "
                      "Commands: `python3 tools/sheet ROPE <sheet.png>`, `python3 tools/sheet PROVE <sheet.png> --box x0 y0 x1 y1`, "
                      "`python3 tools/sheet SELFTEST`.\n"
                      "BUILD WITH /usr/bin/python3 — it carries the library version the instruction pins.")
        if m:
            deliver = m.group(1).rstrip(".,;:)")
            kickoff = f"""Task workspace: {WD}. Instruction: see instruction.md — READ IT FIRST, it defines the exact deliverable.
METHOD: read tools/sheetkit/METHOD.md FIRST. Every sheet is read by it, by every agent.{method}
Tools: bash (full) + tools/sheetkit (drawing toolbox, pure numpy). DELIVERABLE: write the finished file to {deliver}
If that literal path is outside the workspace, write it to output/ instead (same filename).
PROCESS: the deliverable must exist on disk EARLY (a running skeleton is fine) and be REWRITTEN as each part completes; py_compile it after every rewrite.
DELIVER-EARLY LAW: the moment the deliverable exists and is correct, SAY 'The task is complete' and STOP. Do NOT keep verifying, re-checking, or polishing.
You have NO time limit. Work from the records exactly as the instruction says.
Then reply HANDOFF: EL-JEFE DONE"""
        else:
            kickoff = f"""Task workspace: {WD}. Instruction: see instruction.md — READ IT FIRST.
METHOD: read tools/sheetkit/METHOD.md FIRST. Every sheet is read by it, by every agent.{method}
Tools: bash (full) + tools/sheetkit (drawing toolbox, pure numpy). Build output: output/solution.py.
PROCESS: the deliverable must exist on disk EARLY (a running skeleton is fine) and be REWRITTEN as each part completes; py_compile it after every rewrite.
You have NO time limit. Take every gate slowly and correctly.
When the deliverable passes its checks, say 'The task is complete' and stop, or reply HANDOFF: EL-JEFE DONE"""
        messages.append({"role": "user", "content": kickoff})

    rounds = 0
    STALL_ROUNDS = 60
    last_out = 0
    stall = 0
    nudged = False
    NO_OUTPUT_ROUNDS = 0   # early-death guard: no tool call AND no content at all
    standalone_fails = [0]
    while rounds < max_rounds:
        rounds += 1
        outs = [p for p in os.listdir(f"{WD}/output") if
                os.path.isfile(os.path.join(f"{WD}/output", p))]
        om = max((os.path.getmtime(os.path.join(f"{WD}/output", p))
                  for p in outs), default=0)
        if om > last_out:
            last_out, stall = om, 0
        else:
            stall += 1
        if stall >= STALL_ROUNDS and not nudged:
            messages.append({"role": "user", "content": (
                "STALL GUARD: you have produced NOTHING in output/ for 30 rounds. "
                "STOP reading. Write your best deliverable to output/ within the "
                "next 10 rounds, verify it exists and is non-empty, then reply "
                "HANDOFF: EL-JEFE DONE. A delivered 80% beats a perfect nothing.")})
            nudged = True
            stall = 0
            print("[stall-guard] nudge fired", flush=True)
        elif nudged and stall >= STALL_ROUNDS:
            print("[stall-guard] no delivery after nudge — ending with what exists",
                  flush=True)
            break
        try:
            ROUND_START[0] = time.time()
            print(f"[round {len(messages)}] {cur_key} call...", flush=True)
            resp = client.chat.completions.create(
                model="glm-5.3-flash",
                messages=messages,
                tools=TOOLS,
                max_tokens=32768,
            )
        except Exception as e:
            print(f"[api error round {rounds}: {str(e)[:120]}] — retrying in 60s",
                  flush=True)
            time.sleep(60)
            continue
        msg = resp.choices[0].message
        if msg.tool_calls:
            NO_OUTPUT_ROUNDS = 0
            messages.append({"role": "assistant", "content": msg.content or "",
                             "tool_calls": [tc.model_dump() for tc in msg.tool_calls]})
            for tc in msg.tool_calls:
                if tc.function.name == "bash":
                    args = json.loads(tc.function.arguments or "{}")
                    out = run_bash(args.get("command", "true"))
                    messages.append({"role": "tool", "tool_call_id": tc.id,
                                     "content": str(out)})
                    print(f"[{cur_key}] bash: {args.get('command','')[:80]} -> {len(str(out))} chars",
                          flush=True)
            os.makedirs(os.path.dirname(statef), exist_ok=True)
            json.dump({"messages": messages, "current": cur_key}, open(statef, "w"))
            continue
        content = msg.content or ""
        # early-death guard (emergency-spillway fix): empty replies mean the
        # model is malfunctioning — after 3 consecutive, end the task honestly
        if not content.strip():
            NO_OUTPUT_ROUNDS += 1
            print(f"[empty-reply {NO_OUTPUT_ROUNDS}/3]", flush=True)
            if NO_OUTPUT_ROUNDS >= 3:
                print("[early-death] 3 consecutive empty replies — ending task",
                      flush=True)
                break
            messages.append({"role": "assistant", "content": content})
            messages.append({"role": "user", "content": "You sent an empty reply. Respond with content or a tool call."})
            continue
        NO_OUTPUT_ROUNDS = 0
        messages.append({"role": "assistant", "content": content})
        print(f"[{cur_key}] {content[:160]}", flush=True)
        # NATURAL-LANGUAGE RELEASE (the autopsy fix): deliverable exists AND the
        # org says it's done in ANY phrasing -> release, no magic words required
        if deliverable_exists() and declares_done(content):
            if standalone_ok(WD, messages, standalone_fails, statef, cur_key):
                print("[RELEASE] deliverable present + completion declared — task ends",
                      flush=True)
                break
            continue
        m = re.search(r"HANDOFF:\s*([A-Z:-]+)\s*(.*)", content, re.I)
        if m:
            tgt = m.group(1).upper()
            task = m.group(2)
            if "DONE" in tgt:
                # deliver-early law: only release on DONE if the deliverable is
                # actually on disk; otherwise one pointed fix-now nudge
                if deliverable_exists():
                    if standalone_ok(WD, messages, standalone_fails, statef, cur_key):
                        print("[ORG COMPLETE]", flush=True)
                        break
                    continue
                messages.append({"role": "user", "content": (
                    "You declared DONE but no deliverable file was found. Write the "
                    "final deliverable to output/ NOW, verify it is non-empty, then "
                    "stop.")})
                continue
            pair = agent_system(tgt)
            if pair:
                cur_key = tgt
                messages.append({"role": "system", "content": pair[1]})
                messages.append({"role": "user",
                                 "content": f"Control passed to you. Task: {task}"})
                print(f"[handoff] -> {tgt}: {task[:80]}", flush=True)
            else:
                messages.append({"role": "user",
                                 "content": f"Unknown handoff key {tgt}; valid: EL-JEFE FOUNDATION CRYSTAL VERIFIER DOC TRADE:*"})
        elif declares_done(content):
            # says done but no deliverable found yet — one pointed nudge, never a loop
            messages.append({"role": "user", "content": (
                "You indicated the task is complete, but no deliverable file was found. "
                "Write the final deliverable to output/ NOW (or confirm its exact path), "
                "then stop.")})
        else:
            messages.append({"role": "user",
                             "content": "Continue. Use bash to work. End with HANDOFF: <key> <task> when passing control."})
        json.dump({"messages": messages, "current": cur_key}, open(statef, "w"))

    print("task end — state in", statef, flush=True)


if __name__ == "__main__":
    main()
