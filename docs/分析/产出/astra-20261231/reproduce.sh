#!/usr/bin/env bash
# 从任意工作目录执行；每包仅覆盖自己的分析产物，不运行配置生成器。
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
export PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=0
python3 -B "$here/audit.py" sources
for id in 01 02 03 04 05 06 07 08; do
  bash "$here/TASK-$id/reproduce.sh"
done
python3 -B "$here/clean_check.py"
# 保留报告引用的那一次测量；全新无产物目录首次执行时，才以本次运行建立参照。
if [[ ! -f "$here/report-timing.json" ]]; then
  python3 -B "$here/audit.py" record-timing
fi
python3 -B "$here/audit.py" publish
python3 -B "$here/audit.py" verify
