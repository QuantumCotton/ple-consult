#!/bin/bash
# Runs in Harbor's separate verifier container, after the agent finishes; the deliverables arrive as artifacts at their
# paths in the task container. This collects the deliverable, the vendor renderings and programmatic scores the task
# declares and the agent's final message, never through a symlink; then verify.py stages what the judge
# reads, and grader/grade.py asks the judge (JUDGE_BASE_URL, JUDGE_API_KEY, JUDGE_MODEL) about the rubric.
# A grading that fails twice writes GRADER_FAILED.txt and no reward, so the task is
# not measured.
set -u
# remove everything the agent phase left in /logs/verifier, of any type (Harbor's open test-stdout.txt stays)
find /logs/verifier -mindepth 1 -maxdepth 1 ! -name test-stdout.txt -exec rm -rf -- {} + 2>/dev/null
mkdir -p /logs/verifier/submission
cp -a /app/files/. /logs/verifier/submission/ 2>/dev/null || true
for extra in /app/output /.apps_data; do
  [ -d "$extra" ] && [ ! -L "$extra" ] && [ -n "$(ls -A "$extra" 2>/dev/null)" ] || continue
  mkdir -p "/logs/verifier/outside$extra"
  cp -a "$extra"/. "/logs/verifier/outside$extra"/ 2>/dev/null || true
done
# Vendor renderings (transform.py) of the deliverable /app/files/<name>, else the shallowest file of that
# name below /app/files, never /app/output, an app's storage or a symlink: converted from a copy at a path of ours, each
# attempt followed by its exit status (a deliverable that would not convert is logged as such); PDFs get a text twin.
TR=/tests/tools/verifiers/deps/transform.py
RD=/logs/verifier/renderings
mkdir -p "$RD"
render() {  # <deliverable file name> <rendering file name> <transformation>
  local src found= stage rc
  for src in "/app/files/$1" \
             "$(find /app/files/ -name "$1" -type f -printf '%d %p\n' 2>/dev/null | sort -n | head -1 | cut -d' ' -f2-)"; do
    [ -n "$src" ] && [ -f "$src" ] && [ ! -L "$src" ] || continue
    [ "$(realpath -e "$src")" = "$(realpath -e /app/files)/${src#/app/files/}" ] || continue
    found=1
    stage=$(mktemp -d) && cp -P "$src" "$stage/$1" || { rm -rf "$stage"; continue; }
    printf '== %s: %s -> %s\n' "$3" "${src//[[:cntrl:]]/?}" "$2" >> "$RD/transform.log"
    printf '== source %s for %s\n' "$(printf %s "${src#/app/files/}" | base64 -w0)" "$2" >> "$RD/transform.log"
    python3 "$TR" --input "$stage/$1" --output "$RD/$2" --transformation "$3" >> "$RD/transform.log" 2>&1
    rc=$?
    rm -rf "$stage"
    echo "== status $rc for $2" >> "$RD/transform.log"
    [ "$rc" = 0 ] && return 0
  done
  if [ -n "$found" ]; then
    echo "== $3: deliverable $1 FAILED to convert" >> "$RD/transform.log"
  else
    echo "== $3: deliverable $1 not found" >> "$RD/transform.log"
  fi
  return 0
}
render 'ALN-108_PreApplication_Response.docx' 'ALN-108_PreApplication_Response.pdf' docx_to_pdf
render 'ALN-108_PreApplication_Response.docx' 'ALN-108_PreApplication_Response_comments.txt' docx_to_comments_and_changes
for pdf in "$RD"/*.pdf; do
  [ -f "$pdf" ] && python3 "$TR" --input "$pdf" --output "$pdf.txt" --transformation pdf_to_text >> "$RD/transform.log" 2>&1
done
# The apps' database changes since the task started (db_diff.txt, read by 4 criteria): the shutdown dumps the
# apps' state and diffs it with db_diff.py against the baseline start.sh took before it printed "Startup
# complete!", in the container where the apps run; the text is staged as a rendering, only as a regular file. No text
# (no baseline, the snapshot or the diff failed) is a rendering that failed on our side: the trial is not measured.
# the apps' snapshot and db_diff.py ran in the agent's container, where the apps run (task.toml's collect hook):
# the text and its log arrive under /app/output/.helpers_cache
f=/app/output/.helpers_cache/db_diff.txt
printf '== db_diff: %s -> %s\n' "$f" 'db_diff.txt' >> "$RD/transform.log"
if [ ! -L /app/output ] && [ ! -L "${f%/*}" ] && [ -f "$f" ] && [ ! -L "$f" ] && cp -P -- "$f" "$RD/db_diff.txt"; then
  echo "== status 0 for db_diff.txt" >> "$RD/transform.log"
else
  echo "== status 1 for db_diff.txt" >> "$RD/transform.log"
fi
# the agent's final message (the last agent step with text, or a finish tool's), as a new file
python3 -I -S - <<'PY'
import json, os, pathlib, shutil, stat
sub = pathlib.Path("/logs/verifier/submission")
out = sub / "FINAL_MESSAGE.md"
msg = None
MAX_TRAJECTORY = 256 << 20
LOG_TAIL = 16 << 20

def read_regular(path, cap, tail=False):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    try:
        size = os.fstat(fd).st_size
        if not stat.S_ISREG(os.fstat(fd).st_mode) or (size > cap and not tail):
            return None
        if size > cap:
            os.lseek(fd, size - cap, os.SEEK_SET)
        chunks, left = [], cap
        while left > 0:
            chunk = os.read(fd, min(left, 1 << 20))
            if not chunk:
                break
            chunks.append(chunk)
            left -= len(chunk)
        return b"".join(chunks).decode("utf-8", errors="replace")
    except OSError:
        return None
    finally:
        os.close(fd)

def text_of(message):
    if isinstance(message, str):
        return message
    if isinstance(message, list):
        return "\n".join(p["text"] for p in message
                          if isinstance(p, dict) and p.get("type") == "text" and isinstance(p.get("text"), str))
    return ""

def discard(path):
    if os.path.lexists(path):
        shutil.rmtree(path) if os.path.isdir(path) and not os.path.islink(path) else os.unlink(path)

def write_new(path, text):
    discard(path)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)

traj = read_regular("/logs/agent/trajectory.json", MAX_TRAJECTORY)
if traj is not None:
    try:
        steps = json.loads(traj).get("steps") or []
        for step in reversed(steps):
            if not isinstance(step, dict) or step.get("source") != "agent":
                continue
            text = text_of(step.get("message")).strip()
            if text and text != "[tool call]":
                msg = text_of(step.get("message"))
                break
            done = [c.get("arguments", {}).get("message") for c in step.get("tool_calls") or []
                    if isinstance(c, dict) and c.get("function_name") == "finish" and isinstance(c.get("arguments"), dict)]
            done = [m for m in done if isinstance(m, str) and m.strip()]
            if done:
                msg = done[-1]
                break
    except Exception:
        msg = None
if msg is None:
    for log in sorted(pathlib.Path("/logs/agent").glob("*.txt")):
        for line in reversed((read_regular(log, LOG_TAIL, tail=True) or "").splitlines()):
            if line.startswith("{") and '"type":"result"' in line.replace(" ", ""):
                try:
                    msg = json.loads(line).get("result") or None
                except Exception:
                    msg = None
                if not isinstance(msg, str):
                    msg = None
                if msg:
                    break
        if msg:
            break
if msg:
    if sub.is_symlink() or not sub.is_dir():
        raise SystemExit("/logs/verifier/submission is not a directory")
    write_new(out, "# Agent's final message\n\n" + msg.rstrip() + "\n")
else:
    if sub.is_dir() and not sub.is_symlink():
        discard(out)
    write_new("/logs/verifier/no_final_message.txt", "no final agent message found under /logs/agent\n")
PY
cp /tests/ee-w014-aln-108-pre-application-capacity-response-2e4b4edc.json /logs/verifier/ee-w014-aln-108-pre-application-capacity-response-2e4b4edc.json
find /logs/verifier -type l -print -delete > /logs/verifier/symlinks_dropped.txt 2>/dev/null
[ -s /logs/verifier/symlinks_dropped.txt ] || rm -f /logs/verifier/symlinks_dropped.txt


for attempt in 1 2; do
  if python3 /tests/verify.py --submission /logs/verifier/submission --out /logs/verifier/grade.json \
       >> /logs/verifier/grade.log 2>&1; then
    python3 -I -S - <<'PY' && exit 0
import json, math
r = json.load(open("/logs/verifier/grade.json"))["reward"]
if not (isinstance(r, (int, float)) and math.isfinite(r) and 0 <= r <= 1):
    raise SystemExit(f"grade.json's reward {r!r} is not a number from 0 to 1")
json.dump({"reward": r}, open("/logs/verifier/reward.json", "w"))
PY
  fi
  sleep 5
done
tail -n 20 /logs/verifier/grade.log > /logs/verifier/GRADER_FAILED.txt
