#!/usr/bin/env bash
# Requires Python >= 3.9 (standard library only). No installation, external services or CWD dependency.
set -euo pipefail
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
exec python3 -B "$here/analyze.py" --seed 20261231 "$@"
