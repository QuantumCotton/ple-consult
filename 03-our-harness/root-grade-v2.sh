#!/usr/bin/env bash
# grade-v2.sh — grade a v2 deliverable with the task's own evaluator, in a
# fresh scratch dir.  Usage: bash grade-v2.sh <name> [output-dir]
#
# SAFETY: grading hands a COPY of the grader + answer key to the run user for
# the seconds the evaluator runs. So it REFUSES while any org run is live, and
# it seals its scratch dir root-only the moment the grade finishes. Run seal.sh
# after if this script is interrupted.
set -u
NAME="${1:-runv2}"
OUTDIR="${2:-/home/examrun/ple-clean/ws-v2/output}"
B=/home/examrun/ple-clean
T=data-hall-mep-routing
SRC=$B/tasks/$T
G=/tmp/grade-$NAME
ROOTOUT=/tmp/grade-$NAME.root
if pgrep -u examrun -f "harness-v2/runner.py" >/dev/null; then
  echo "REFUSED: an org run is live — do not hand the grader to the run user mid-run."; exit 9
fi
trap 'chown -R root:root "$G" 2>/dev/null; chmod -R go-rwx "$G" 2>/dev/null' EXIT
rm -rf "$G" "$ROOTOUT"; mkdir -p "$G/output" "$ROOTOUT"
cp -r "$SRC/tests/evaluator/frontier_eval" "$G/frontier_eval"
cp "$OUTDIR/solution.py" "$G/output/solution.py"
cp "$OUTDIR/reconciliation.json" "$G/output/" 2>/dev/null || true
# stage the deliverable ALONE too, to prove the standalone claim independently
A=/tmp/alone-$NAME; rm -rf "$A"; mkdir -p "$A/output"; cp "$OUTDIR/solution.py" "$A/output/"
chown -R examrun:examrun "$G" "$A"
echo "--- standalone proof (deliverable ALONE in an empty folder, as graded) ---"
(cd "$A" && timeout 300 sudo -u examrun /usr/bin/python3 output/solution.py "$A/model.ifc" > "$ROOTOUT/alone.out" 2>&1; echo "exit=$?")
echo "model bytes: $(stat -c %s "$A/model.ifc" 2>/dev/null || echo 0)"; tail -c 400 "$ROOTOUT/alone.out"
echo; echo "--- official evaluator ---"
cd "$G" && sudo -u examrun bash frontier_eval/run_eval.sh "$B/venv084/bin/python" "$G" > "$ROOTOUT/eval.out" 2>&1
echo "rc=$?"; head -c 300 "$ROOTOUT/eval.out"
echo; echo "--- metrics ---"
sudo -u examrun "$B/venv084/bin/python" - "$G" <<'EOF'
import json, sys
G = sys.argv[1]
try:
    m = json.load(open(G + "/metrics.json"))
except Exception as e:
    print("no metrics.json:", e); sys.exit(0)
print("combined_score:", m.get("combined_score"), "| valid:", m.get("valid"), "| exec_status:", m.get("exec_status"))
print("reason:", str(m.get("reason"))[:900])
print("clash_count:", m.get("clash_count"), "| violation_rate:", m.get("violation_rate"), "| script_seconds:", m.get("script_seconds"))
g = m.get("gates", {})
print("gate_1_no_hard_clash:", g.get("gate_1_no_hard_clash"))
c = g.get("gate_2_connectivity") or {}
print("gate_2 passed:", c.get("passed"))
print("  unserved_rows:", json.dumps(c.get("unserved_rows")))
print("  unreached_consumers:", json.dumps(c.get("unreached_consumers")))
print("  disconnected:", json.dumps(c.get("disconnected"))[:400])
cov = c.get("coverage") or {}
for row in sorted(cov):
    print("   row %s: %s" % (row, {k: round(v, 3) for k, v in cov[row].items()}))
try:
    a = json.load(open(G + "/artifacts.json"))["report"]
    print("--- violations by rule ---")
    tot = 0
    for r, v in a.get("violations_by_rule", {}).items():
        tot += v["n_violations"]
        print("   %-34s checkable=%3d violations=%d" % (r, v["n_checkable"], v["n_violations"]))
    print("   TOTAL:", tot)
    print("gate_0:", json.dumps(a.get("gate_0"))[:300])
except Exception as e:
    print("artifacts:", e)
EOF
# grade done: the scratch dir goes root-only before this line (also via trap)
chown -R root:root "$G" "$A" 2>/dev/null; chmod -R go-rwx "$G" "$A" 2>/dev/null
echo "[sealed scratch: $(bash /root/exam400k/isocheck.sh >/dev/null 2>&1 && echo clean || echo BREACH)]"
