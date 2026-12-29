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
# This task files its document in the document store (the instruction names no workspace path), so when the workspace
# holds no file of that name the store is read too: its municipal commissioning folder, then the shallowest file of that
# name, in the admin files the collect hook's snapshot exported (files/, user_files/admin/), then in the store's own data
# directory; never a path through a symlink. A store copy is collected beside the workspace (submission/.document_store/
# <its path>) and recorded as such, so the grader reads it as it reads a workspace deliverable.
TR=/tests/tools/verifiers/deps/transform.py
RD=/logs/verifier/renderings
mkdir -p "$RD"
DS=/app/tools/.apps_data/nextcloud_browser
NC=/var/www/nextcloud/data/admin/files
render() {  # <deliverable file name> <rendering file name> <transformation>
  local src found= stage rc rel
  for src in "/app/files/$1" \
             "$(find /app/files/ -name "$1" -type f -printf '%d %p\n' 2>/dev/null | sort -n | head -1 | cut -d' ' -f2-)" \
             "$DS/files/DER_Program/Commissioning/Municipal/$1" "$DS/user_files/admin/DER_Program/Commissioning/Municipal/$1" \
             "$(find "$DS/files/" "$DS/user_files/admin/" -name "$1" -type f -printf '%d %p\n' 2>/dev/null | sort -n | head -1 | cut -d' ' -f2-)" \
             "$NC/DER_Program/Commissioning/Municipal/$1" \
             "$(find "$NC/" -name "$1" -type f -printf '%d %p\n' 2>/dev/null | sort -n | head -1 | cut -d' ' -f2-)"; do
    [ -n "$src" ] && [ -f "$src" ] && [ ! -L "$src" ] || continue
    case "$src" in
      /app/files/*) [ "$(realpath -e "$src")" = "$(realpath -e /app/files)/${src#/app/files/}" ] || continue
                    rel=${src#/app/files/} ;;
      *) [ -z "$found" ] && [ "$(realpath -e "$src")" = "$src" ] || continue   # the store only if the workspace has none
         rel=.document_store$src
         mkdir -p "/logs/verifier/submission/${rel%/*}" && cp -P "$src" "/logs/verifier/submission/$rel" || continue ;;
    esac
    found=1
    stage=$(mktemp -d) && cp -P "$src" "$stage/$1" || { rm -rf "$stage"; continue; }
    printf '== %s: %s -> %s\n' "$3" "${src//[[:cntrl:]]/?}" "$2" >> "$RD/transform.log"
    printf '== source %s for %s\n' "$(printf %s "$rel" | base64 -w0)" "$2" >> "$RD/transform.log"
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
render 'Municipal_Witness_Test_Package.docx' 'Municipal_Witness_Test_Package.pdf' docx_to_pdf
for pdf in "$RD"/*.pdf; do
  [ -f "$pdf" ] && python3 "$TR" --input "$pdf" --output "$pdf.txt" --transformation pdf_to_text >> "$RD/transform.log" 2>&1
done
# Programmatic rubric items (4): the shutdown snapshot dumps the web apps' state under
# /.apps_data, then code_verifier.py runs each item's check from /tests with the
# environment its rubric entry declares; scores land in /logs/verifier/programmatic/<verifier id>.json.
mkdir -p /logs/verifier/programmatic
# the apps' snapshot ran in the agent's container, where they run (task.toml's collect hook)
cp /logs/agent/snapshot.log /logs/verifier/programmatic/snapshot.log 2>/dev/null || echo "no snapshot.log: the collect hook did not run" > /logs/verifier/programmatic/snapshot.log
python3 -I - /tests/ee-w014-municipal-witness-test-package-9c4c2f8b.json /tests/tools/verifiers/code_verifier.py /logs/verifier/programmatic <<'PY'
import json, os, pathlib, shutil, subprocess, sys
task_json, verifier, out = sys.argv[1], sys.argv[2], pathlib.Path(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
d = json.loads(pathlib.Path(task_json).read_text(encoding="utf-8"))
py = shutil.which("python") or sys.executable      # the rubric entry's command runs `python`
for r in d.get("rubrics") or []:
    sc = r.get("score") or {}
    if sc.get("type") != "programmatic":
        continue
    vid = sc["VERIFIER_ID"]
    env = {**os.environ, **{k: str(v) for k, v in sc.items() if k.isupper()},
           "SCORE_PATH": str(out / f"{vid}.json"), "CONVERSATION_PATH": sc.get("conversation_path", "")}
    timeout = int(sc.get("TIMEOUT_SECONDS") or 300) + 60
    try:
        p = subprocess.run([py, verifier], env=env, capture_output=True, text=True, timeout=timeout)
        log = f"exit {p.returncode}\n{p.stdout[-4000:]}\n{p.stderr[-4000:]}"
    except subprocess.TimeoutExpired:
        log = f"code_verifier exceeded {timeout} s"
    (out / f"{vid}.log").write_text(log, encoding="utf-8")
PY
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
cp /tests/ee-w014-municipal-witness-test-package-9c4c2f8b.json /logs/verifier/ee-w014-municipal-witness-test-package-9c4c2f8b.json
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
