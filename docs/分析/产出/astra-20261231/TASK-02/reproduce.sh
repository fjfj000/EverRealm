#!/usr/bin/env bash
# Python 3.8+ 标准库；确定性扫描，无 pip 依赖、无随机抽样。
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# 以该批次首次实测时间标记产物；避免复现因墙钟不同而改变 JSON 字节。
export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-1798707207}"
python3 -B "$here/faith_model.py" --seed 20261231
exec python3 -B "$here/verify_results.py"
