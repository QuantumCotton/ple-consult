#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH="$PWD/entry"
python3 -m unittest discover -s qa -p 'test*.py' -v
