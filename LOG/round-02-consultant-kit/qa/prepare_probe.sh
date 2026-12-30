#!/usr/bin/env bash
# Public development ONLY. Creates a NEW, deliberately non-submittable working copy.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
target=${1:?Use a fresh external directory}
bash "$here/prepare.sh" "$target"
cp "$here/public_probe.py" "$target/public_probe.py"
python3 - "$target" "${2:-}" <<'PY'
from pathlib import Path
import sys
folder=Path(sys.argv[1])
p=folder/'submission.yaml'
s=p.read_text()
if sys.argv[2]:
    # Take just the model settings from the former local-only development manifest.
    lines=Path(sys.argv[2]).read_text().splitlines()
    opts=[l for l in lines if l.startswith(('model_api: ', 'model_base_url: '))]
    if len(opts)!=2 or not opts[0].startswith("model_api: openai-compatible/") or not opts[1].startswith('model_base_url: https://') or any(k in opts[1] for k in ('@','?','#')):
        raise SystemExit("Provide a key-free local development manifest or omit it for the official model.")
    s=s.replace('model_api: google-cloud/gemini-3.8-flash','\n'.join(opts))
p.write_text(s.replace('{src}/serve.py','{src}/public_probe.py').replace('name: plan-handoff','name: public-proof-probe'))
PY
git -C "$target" add public_probe.py submission.yaml
git -C "$target" diff --cached --check
printf '%s\n' 'Dev only. Keep this checkout separate. Run only on public drawings with --no-export.'
