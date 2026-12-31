#!/usr/bin/env bash
# EverRealm TASK-01 ~ TASK-08 一键复现脚本
# 依赖：Python 3.10+（仅标准库，无第三方依赖）
# 用法：bash docs/分析/产出/20261231-deepseek/reproduce.sh
# 产物：docs/分析/产出/20261231-deepseek/{metrics.json, tables/*.csv}
set -euo pipefail

cd "$(dirname "$0")/../../../.."
echo "[EverRealm] 仓库根目录: $(pwd)"

SEED="${SEED:-20261231}"
BATTLES="${BATTLES:-2000}"

echo "--- 1/2 复跑既有模块自检脚本（只读校验，不改仓库） ---"
python3 docs/设定/建筑/工具/check_economy_balance.py       | tail -3
python3 docs/设定/职业/工具/check_profession_system.py      | tail -3
python3 docs/设定/领地/工具/check_territory_hierarchy.py    | tail -3
python3 docs/设定/领地/工具/check_territory_status_sim.py   | tail -3
python3 docs/设定/势力/工具/check_faction_module.py         | tail -3
python3 docs/设定/兵种/工具/check_unit_system.py            | tail -3
python3 docs/设定/世界/工具/check_world_map.py              | tail -3
python3 docs/设定/贸易/工具/check_trade_system.py           | tail -3
python3 docs/科技/工具/check_tech_tree.py                   | tail -3
python3 docs/一次性行动/工具/check_actions.py               | tail -3

echo "--- 2/2 运行 TASK-01~08 统计与模拟（seed=${SEED}, battles=${BATTLES}） ---"
python3 docs/分析/产出/20261231-deepseek/scripts/run_all.py --seed "${SEED}" --battles "${BATTLES}"

echo "完成。产物:"
ls -1 docs/分析/产出/20261231-deepseek/metrics.json
ls -1 docs/分析/产出/20261231-deepseek/tables/*.csv | sed 's/^/  /'
