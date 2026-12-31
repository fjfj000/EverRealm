#!/usr/bin/env bash
# Python 3.8+ 标准库；确定性场景，固定种子供交接溯源。不创建 pycache。
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# 以该批次首次实测时间标记产物；避免复现因墙钟不同而改变 JSON 字节。
export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-1798707354}"
python3 -B "$here/profession_model.py" --seed 20261231
exec python3 -B "$here/verify_results.py"
