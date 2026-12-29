#!/usr/bin/env bash
# checkmark-v2.sh — one check-mark line every run, for Telegram.
#   ✓ MOVING   · ✅ DELIVERED   · ⚠ STALLED   · 🏁 COMPLETE
# REPORT-ONLY: never launches, kills, or relaunches anything.
set -u
B=/home/examrun/ple-clean; W=$B/ws-v2; LOG=$B/run-v2.log; LEDGER=$B/run-v2-ledger.txt
STATE=/tmp/checkmark-v2.state
now=$(date +%s)
rounds=$(grep -c "call\.\.\." "$LOG" 2>/dev/null || echo 0)
role=$(grep -oE "\] (EL-JEFE|FOUNDATION|SLIM|CRYSTAL|VERIFIER|DOC|TRADE:[A-Z]+) " "$LOG" 2>/dev/null | tail -1 | tr -d '[] ')
[ -z "$role" ] && role=EL-JEFE
last_write=$(find "$W" -type f -not -path "*/tools/*" -not -name "*.pyc" -not -name convo.json -printf '%T@\n' 2>/dev/null | sort -n | tail -1 | cut -d. -f1)
age=$(( ${last_write:-0} > 0 ? now - last_write : 999 ))
deliver=$(find "$W/output" -maxdepth 1 -type f -size +200c ! -name "*.pyc" 2>/dev/null | head -1)
alive=$(pgrep -u examrun -f "harness-v2/runner.py" | head -1)
prev_rounds=$(cat "$STATE" 2>/dev/null | cut -d: -f1); prev_role=$(cat "$STATE" 2>/dev/null | cut -d: -f2)
echo "$rounds:$role" > "$STATE"

proofs=$(ls "$W"/proof/*.png 2>/dev/null | wc -l)
stages=""
[ "$proofs" -gt 0 ] && stages=" · proofs $proofs"
[ -f "$W/state/foundation.json" ] && stages="$stages · foundation ✓"
[ -n "$(ls "$W"/state/*_routes.json 2>/dev/null)" ] && stages="$stages · routes ✓"
[ -n "$(ls "$W"/state/verdicts/ 2>/dev/null)" ] && stages="$stages · verdicts $(ls "$W"/state/verdicts | wc -l)"

if grep -qE "DELIVERABLE PRESENT" "$LEDGER" 2>/dev/null; then
  if [ ! -f /tmp/checkmark-v2-done ]; then
    echo "🏁 COMPLETE — deliverable on disk · $(basename "$deliver" 2>/dev/null) · rounds $rounds"
    touch /tmp/checkmark-v2-done
  fi
  exit 0
fi
if [ -z "$alive" ]; then
  echo "⚠ RUNNER DOWN — no runner process · last: $role round $rounds · last write ${age}m ago · supervisor should refire"
  exit 0
fi
# Movement = rounds advancing OR files landing. A reading phase writes nothing
# for a long time while the round counter climbs — that is work, not a stall.
if [ "$age" -gt 40 ] && [ "$rounds" = "$prev_rounds" ]; then
  echo "⚠ STALLED — $role · round $rounds (unchanged) · no file written for ${age}m$stages"
  exit 0
fi
if [ "$rounds" = "$prev_rounds" ]; then
  echo "· thinking — $role · round $rounds (unchanged) · last write ${age}m ago$stages"
else
  echo "✓ MOVING — $role · round $rounds (was ${prev_rounds:-0}) · last write ${age}m ago$stages"
fi
