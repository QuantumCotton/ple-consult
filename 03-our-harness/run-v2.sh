#!/usr/bin/env bash
# run-v2.sh — fire the method-driven org on a fresh workspace, and watch it.
#
#   bash run-v2.sh <task-name>              fire (resumes from checkpoint if one exists)
#   bash run-v2.sh <task-name> --fresh      wipe the workspace first, then fire
#
# What this does differently from every run before it:
#   * the org reads drawings by THE METHOD (tools/sheetkit), not by a law file
#   * no law file is staged — the workspace holds instruction, sheets, toolbox
#   * the agent's EYES work: the run key is exported into its environment, so
#     the rope/words stages can run (no hunting for keys, no guesswork)
#   * a supervisor actually watches: a dead runner with no deliverable is refired
#     from its checkpoint; a quota wall is slept out; a deliverable ends it
set -u
TASK="${1:?usage: run-v2.sh <task-name> [--fresh]}"
FRESH="${2:-}"
B=/home/examrun/ple-clean
W=$B/ws-v2
LOG=$B/run-v2.log
LEDGER=$B/run-v2-ledger.txt
MAX_FIRES=40

now() { date '+%m-%d %H:%M:%S'; }
log() { echo "[$(now)] $*" | tee -a "$LEDGER"; }

# ---- isolation, every fire (the breach that tainted the first 1.0) ----
if [ -r /root/exam400k ] || [ -r /root/.hermes/.env ]; then
  log "ISOLATION BREACH: /root readable by run user — STOP"; exit 9
fi
for d in "$B"/tasks/*/tests "$B"/grade "$B"/grade-run13 "$B"/grade-off; do
  if [ -e "$d" ] && [ -r "$d" ]; then log "ISOLATION BREACH: $d readable — STOP"; exit 9; fi
done

# ---- key: the agent's eyes. Only the run key, only in the environment. ----
KEYFILE=$B/.runkey2
[ -r "$KEYFILE" ] || { log "no run key at $KEYFILE — STOP"; exit 9; }
export ZAI_API_KEY="$(grep '^ZAI2_API_KEY=' "$KEYFILE" | cut -d= -f2-)"
export ZAI2_API_KEY="$ZAI_API_KEY"
export PYTHONUNBUFFERED=1

if [ "$FRESH" = "--fresh" ]; then
  log "fresh workspace"
  rm -rf "$W"; mkdir -p "$W/output" "$W/state" "$W/proof" "$W/trades" "$W/input"
  SRC=$(ls -d "$B"/tasks/"$TASK"/environment/filesystem/*/ 2>/dev/null | head -1)
  cp "$SRC"input/*.png "$W/input/" 2>/dev/null
  cp "$B/tasks/$TASK/instruction.md" "$W/"
  cp -r "$B/toolbox/tools" "$W/tools"
fi
[ -f "$W/instruction.md" ] || { log "no instruction.md in $W — stage it first (--fresh)"; exit 9; }
[ -d "$W/tools/sheetkit" ] || cp -r "$B/toolbox/tools" "$W/tools"

# ---- probe the key before spending a fire (launch law) ----
code=$(curl -s -m 60 -o /tmp/v2probe.json -w '%{http_code}' \
  https://api.z.ai/api/coding/paas/v4/chat/completions \
  -H "Authorization: Bearer $ZAI_API_KEY" -H "Content-Type: application/json" \
  -d '{"model":"glm-5.3-flash","messages":[{"role":"user","content":"ok"}],"max_tokens":5}')
log "key probe -> HTTP $code"

FIRES=0
while [ "$FIRES" -lt "$MAX_FIRES" ]; do
  FIRES=$((FIRES+1))
  # deliverable present and non-empty -> done
  if ls "$W"/output/* >/dev/null 2>&1 && [ -n "$(find "$W/output" -maxdepth 1 -type f -size +200c ! -name '*.pyc' | head -1)" ] \
     && grep -qE "\[RELEASE\]|\[ORG COMPLETE\]|task end" "$LOG" 2>/dev/null; then
    log "DELIVERABLE PRESENT — run complete after $FIRES fires"; exit 0
  fi
  log "fire #$FIRES"
  cd "$W" && "$B/venv/bin/python" "$B/harness-v2/runner.py" --ws "$W" >> "$LOG" 2>&1
  rc=$?
  log "runner exited rc=$rc"
  if grep -qE "\[RELEASE\]|\[ORG COMPLETE\]" "$LOG"; then
    log "DELIVERABLE PRESENT + completion declared — done"; exit 0
  fi
  if grep -qE "\[ORG COMPLETE\]|nothing remains" "$LOG" && ls "$W"/output/* >/dev/null 2>&1; then
    log "DELIVERABLE PRESENT — done"; exit 0
  fi
  # quota wall: sleep to the reset timestamp the error carries, then refire
  reset=$(grep -oE "will reset at [0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}" "$LOG" | tail -1 | sed 's/will reset at //')
  if [ -n "$reset" ]; then
    target=$(date -u -d "$reset" +%s 2>/dev/null || echo 0)
    wait=$(( target - $(date +%s) + 90 ))
    if [ "$wait" -gt 0 ] && [ "$wait" -lt 20000 ]; then
      log "quota wall — sleeping ${wait}s to $reset UTC"
      sleep "$wait"
      continue
    fi
  fi
  sleep 20
done
log "max fires reached — stopping for a human"
exit 7
