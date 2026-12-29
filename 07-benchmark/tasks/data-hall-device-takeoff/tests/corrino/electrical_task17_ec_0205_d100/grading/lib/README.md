# `grading/lib` — the grader's own code, vendored

`grading/verification/run_grade.py` puts this folder **first** on
`sys.path`; the walk-up to a checkout (`TASKGEN_ROOT`, `JUDGE_CLIENT_REPO`) is
only a fallback.

```
python -m venv .venv
.venv/bin/pip install -r grading/requirements.txt
.venv/bin/python grading/verification/run_grade.py <submission.zip> \
    --metrics-out metrics.json --artifacts-out artifacts.json
```

## What is here

| package | what is here |
|---|---|
| `equipment_counts` | every `.py` in the package |
| `taskgen` | 2 module(s) reached at grade time |
