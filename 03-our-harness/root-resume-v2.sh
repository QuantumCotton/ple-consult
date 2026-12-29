#!/usr/bin/env bash
# resume-v2.sh — resume the v2 run from its checkpoint (the read is NOT redone).
# The agent gets the standalone rule and fixes its own deliverable; the gate
# refuses to release until it runs alone. Fire from a clean shell.
set -u
B=/home/examrun/ple-clean; W=$B/ws-v2
LOG=$B/run-v2.log; LEDGER=$B/run-v2-ledger.txt
if pgrep -u examrun -f "harness-v2/runner.py" >/dev/null; then echo "a runner is already live — not resuming"; exit 3; fi
# isolation, every fire — probed AS THE RUN USER (never as root: root can read
# everything, so a root-side test either proves nothing or false-alarms)
bash /root/exam400k/isocheck.sh && { echo "clean room sealed"; } || { echo "NOT FIRING"; exit 9; }
export ZAI_API_KEY="$(grep '^ZAI2_API_KEY=' $B/.runkey2 | cut -d= -f2-)"
export ZAI2_API_KEY="$ZAI_API_KEY" PYTHONUNBUFFERED=1
code=$(curl -s -m 60 -o /dev/null -w '%{http_code}' https://api.z.ai/api/coding/paas/v4/chat/completions \
  -H "Authorization: Bearer $ZAI_API_KEY" -H "Content-Type: application/json" \
  -d '{"model":"glm-5.3-flash","messages":[{"role":"user","content":"ok"}],"max_tokens":5}')
echo "[$(date '+%m-%d %H:%M:%S')] resume (standalone gate) — key probe HTTP $code — model was graded 0.0 ERR_EXEC (imported sheetkit)" | tee -a "$LEDGER"
[ "$code" = "200" ] || { echo "key not answering — not firing"; exit 9; }
cp "$W/output/solution.py" "$B/runs/v2-solution-graded-0.0-ERR_EXEC.py" 2>/dev/null   # keep the failing artifact
cd "$W" && setsid nohup "$B/venv/bin/python" "$B/harness-v2/runner.py" --ws "$W" >> "$LOG" 2>&1 < /dev/null &
sleep 3
pgrep -u examrun -f "harness-v2/runner.py" >/dev/null && echo "runner resumed from checkpoint" || echo "runner did not start"
