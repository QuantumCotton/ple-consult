#!/usr/bin/env bash
# Creates a clean, local candidate outside of this development folder.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd -P)
target=${1:?Provide a brand new target directory}
target=$(realpath -m "$target")
if [[ "$target" = "$root" || "$target" = "$root"/* || -e "$target" ]]; then
  echo "Choose a new directory outside this bundle." >&2
  exit 2
fi
mkdir -p "$target"
for f in .gitignore LICENSE NOTICE README.md requirements.txt submission.yaml control.py desk.py gateway.py papers.py reader.py serve.py solid.py taskbridge.py wire.py; do
  cp "$root/entry/$f" "$target/"
done
git -C "$target" init -q
git -C "$target" add .
git -C "$target" diff --cached --check
echo "New local candidate staged. No commit, push, model call or evaluation performed."
