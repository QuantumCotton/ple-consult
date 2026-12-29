#!/usr/bin/env bash
# isocheck.sh — THE isolation check. Exits 0 only when the RUN USER cannot read
# any answer key, grader, or prior-solution tree. Always probes AS examrun:
# testing as root proves nothing (root can read everything — a launcher once
# tripped its own alarm that way). Safe to call from any launcher.
B=/home/examrun/ple-clean
sudo -u examrun bash -c '
n=0
for p in /root/exam400k /root/.hermes/.env "$0"/tasks/*/tests '"$B"'/grade '"$B"'/grade-run13 '"$B"'/grade-off; do
  if [ -r "$p" ]; then echo "ISOLATION BREACH (run user can read): $p"; n=$((n+1)); fi
done
# a readable answer key anywhere on disk is a breach, whatever folder it sits in
while IFS= read -r f; do echo "ISOLATION BREACH (readable key): $f"; n=$((n+1)); done < <(find / -xdev -readable \( -name "ground_truth*" -o -name "evaluate_submission*" \) -not -path "/proc/*" 2>/dev/null | head -5)
exit $n'
