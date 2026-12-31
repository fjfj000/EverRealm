#!/usr/bin/env bash
# 仅需 Python 3.9+ 标准库；显式固定种子，每个流派每套方案1,000条轨迹。
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 -B "$here/simulate.py" --seed 20261231 --samples 1000
