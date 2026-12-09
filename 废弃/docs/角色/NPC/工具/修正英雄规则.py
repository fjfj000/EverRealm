# -*- coding: utf-8 -*-
"""修正英雄属性里与新规则冲突的旧字段。

旧版「剧情英雄预算」按 20 个事件、R3/R4 混合分配，
与现在的「50 个事件全部 R5」冲突。此脚本每次生成英雄池前先跑一遍，
保证规则字段与事件表一致。

用法：
    python3 docs/角色/NPC/工具/修正英雄规则.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
ATTR = ROOT / "docs/角色/NPC/输入/英雄属性.json"


def main():
    with open(ATTR, encoding="utf-8") as fh:
        data = json.load(fh)

    events = data.get("剧情英雄事件", [])
    stage_count = {}
    for e in events:
        stage = e.get("阶段", "")
        stage_count[stage] = stage_count.get(stage, 0) + 1

    data["剧情英雄预算"] = {
        "总数": len(events),
        "珍稀度": "全部 R5",
        "说明": (
            "50 个剧情英雄各绑一个传奇事件，全部 R5。"
            "不再有 R3/R4 的剧情英雄——R1-R4 只从模板池随机出生，无事件触发。"
        ),
        "阶段分布": dict(sorted(stage_count.items())),
        "为何集中在S5": (
            "S5 逐鹿要求声望 1200 + 户部兵部 + 伸手中原，"
            "是玩家真正进入天下格局的起点。限定英雄应集中在这里出现。"
        ),
    }

    data["珍稀度保护"] = [
        {"规则": "剧情与轮回英雄全部 R5",
         "说明": "不存在 R1-R4 的限定英雄。R1-R4 只从模板池随机出生。"},
        {"规则": "R5 同时在世最多 10 个",
         "说明": "达到 10 个时 R5 停止出世，剧情与轮回都停。降到 9 个以下恢复。"},
        {"规则": "每个剧情事件全局一次",
         "说明": "达成一次即绑定该英雄，不会重复赠送。"},
        {"规则": "剧情英雄不进入模板池",
         "说明": "只在达成条件时出现，不会随机刷出。"},
        {"规则": "轮回英雄可循环",
         "说明": "50 个出完后从池头重新开始，允许重名。"},
    ]

    with open(ATTR, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)

    print(f"已修正 {ATTR.name}")
    print(f"  剧情英雄 {len(events)} 个，阶段分布 {data['剧情英雄预算']['阶段分布']}")


if __name__ == "__main__":
    main()
