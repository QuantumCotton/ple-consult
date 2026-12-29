#!/usr/bin/env bash
# seal.sh — re-tighten everything the run user must never read, then prove it
# as the run user. Idempotent; run after ANY grading or file operation that
# may have loosened ownership.
B=/home/examrun/ple-clean
chmod 700 /root
chown -R root:root "$B"/tasks/*/tests "$B"/grade "$B"/grade-run13 "$B"/grade-off 2>/dev/null
chmod -R go-rwx   "$B"/tasks/*/tests "$B"/grade "$B"/grade-run13 "$B"/grade-off 2>/dev/null
# grading scratch dirs hold a copy of the grader + answer key: root-only, always
for d in /tmp/grade-*; do [ -e "$d" ] && { chown -R root:root "$d"; chmod -R go-rwx "$d"; }; done
find "$B" -maxdepth 6 -name "ground_truth*.ifc" -not -path "*/venv*" 2>/dev/null | while read -r f; do chown root:root "$f"; chmod go-rwx "$f"; done
echo "re-tightened. proving as the run user:"
bash /root/exam400k/isocheck.sh; rc=$?
[ $rc -eq 0 ] && echo "SEALED — run user can read no grader, key, or prior-solution tree" || echo "STILL BREACHING ($rc)"
exit $rc
