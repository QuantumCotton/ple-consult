"""Run ONE authorized public drawing trial with proof capture, outside any entry.

This invokes the real development model and can incur charges. No live calls when
imported. Use proof.py directly for replaying a saved public journal offline.
"""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from proof import recover


def launch(a):
    dest = a.out.resolve()
    probe = a.probe.resolve()
    kit = a.kit.resolve()
    if dest.is_relative_to(probe) or dest.is_relative_to(
        Path(__file__).resolve().parents[1]
    ):
        raise ValueError("Use a fresh directory outside the entry and handoff")
    if not re.fullmatch("[a-z0-9_-]+", a.task):
        raise ValueError("Specify one public development task")
    if (probe / "public_probe.py").read_bytes() != Path(__file__).with_name(
        "public_probe.py"
    ).read_bytes() or "{src}/public_probe.py" not in (
        probe / "submission.yaml"
    ).read_text():
        raise ValueError("Choose the prepared public probe checkout")
    for name in ("reader.py", "wire.py", "gateway.py", "serve.py"):
        if (probe / name).read_bytes() != (
            Path(__file__).resolve().parents[1] / "entry" / name
        ).read_bytes():
            raise ValueError("Probe differs from reader revision")
    files = sorted(a.sheets.resolve().glob("*.png"))
    if not files:
        raise ValueError("Provide a directory containing the original public PNG files")
    cmd = [
        "uv",
        "run",
        "python",
        "eval/run.py",
        str(probe),
        "--tasks",
        a.task,
        "--env-file",
        str(a.env_file.resolve(strict=True)),
        "--out",
        str(dest / "trial"),
        "--no-export",
        "--trials",
        "1",
        "--attempts",
        "1",
    ]
    if a.tasks_dir:
        cmd.extend(("--tasks-dir", str(a.tasks_dir.resolve(strict=True))))
    dest.mkdir(parents=True, exist_ok=False, mode=0o700)
    rc = subprocess.run(cmd, cwd=kit, check=False).returncode
    trials = [
        p
        for p in (dest / "trial").rglob("serve.log")
        if "PLE_PROOF_V2 " in p.read_text(errors="ignore")
    ]
    if len(trials) != 1:
        print(
            "No unique proof journal. Inspect the trial for an early stop or missing log.",
            file=sys.stderr,
        )
        return rc or 2
    log = trials[0]
    root, summary = recover(log, files, dest)
    rows = [
        json.loads(v[8:])
        for v in log.read_text(errors="replace").splitlines()
        if v.startswith("ROLE_V2 ")
    ]
    (dest / "calls.json").write_text(json.dumps(rows, indent=2) + "\n")
    print(
        "Saved",
        len(summary),
        "region attempts under",
        root,
        ". Evaluator exit code",
        rc,
    )
    return rc


if __name__ == "__main__":
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    for flag in ["kit", "probe", "env-file", "sheets", "out", "tasks-dir"]:
        p.add_argument("--" + flag, required=flag != "tasks-dir", type=Path)
    p.add_argument("--task", required=True)
    sys.exit(launch(p.parse_args()))
