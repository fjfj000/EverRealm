#!/usr/bin/env bash
# 一键复现本批次 TASK-01 ~ TASK-08 跑数。
# 依赖：Python 3.11+、numpy。不修改任何权威输入 JSON / xlsx / 导表产物。
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
cd "$ROOT"
echo "ROOT=$ROOT"
echo "seed=20261231 battles_core=2000 battles_side=1000"
python3 docs/分析/产出/20261231-grok47/scripts/run_all.py \
  --seed 20261231 \
  --battles-core 2000 \
  --battles-side 1000
