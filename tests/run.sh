#!/usr/bin/env bash
set -euo pipefail

repo_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd "$repo_dir"

python3 -m unittest discover -v
node tests/test_model.js
python3 -m py_compile azdo_tasks.py tests/*.py
if [[ ${SKIP_OMARCHY_VALIDATE:-0} != 1 ]]; then
  omarchy plugin validate "$repo_dir"
fi
