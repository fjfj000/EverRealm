#!/usr/bin/env bash
# 仅需 Python 3.9+ 标准库；脚本自身定位仓库，不依赖调用者当前目录。
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 -B "$here/simulate.py" --seed 20261231
