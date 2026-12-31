#!/usr/bin/env bash
# Bash、Python 3.9+ 标准库；不需要 pip、网络或已导出的配置。可在任意工作目录运行。
set -euo pipefail
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
export PYTHONDONTWRITEBYTECODE=1
export PYTHONHASHSEED=0
python3 -B "$here/run.py" --seed 20261231
python3 -B "$here/verify.py"
