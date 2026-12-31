#!/usr/bin/env bash
# 仅用 Python 标准库和 C++17；文件定位不依赖调用者当前目录。传 JOBS=1 可串行复核。
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
python3 -B "$here/../../../../../docs/设定/兵种/工具/check_unit_system.py"
python3 -B "$here/run.py" --seed 20261231 --trials 2000 --jobs "${JOBS:-6}"
exec python3 -B "$here/verify.py"
