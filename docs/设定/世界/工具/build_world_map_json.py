#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
EverRealm 【世界地图】模块（BL-02）130 领地战略拓扑构造脚本（大圆五方格局）。

读取单一事实源 docs/设定/领地/输入/territory_hierarchy.json，
构建「有机不规则大圆」大陆格局：
  - 中央：广和府（P_GH，5县25领地）——四向通衢枢纽
  - 东方：朝山府（P_CS，6县30领地）
  - 西方：潘洲府（P_PZ，5县25领地）
  - 北方：嘉应府（P_JY，5县25领地）
  - 南方：雷阳府（P_LY，5县25领地）
形成「中央十字辐射（4组）+ 四方外环互联（4组）= 8组跨府战略网」与环海近海航道，
输出至 docs/设定/世界/输入/world_map.json。

用法：
  python3 docs/设定/世界/工具/build_world_map_json.py
"""
from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
TERRITORY_PATH = ROOT / "docs" / "设定" / "领地" / "输入" / "territory_hierarchy.json"
OUT_PATH = Path(__file__).resolve().parent.parent / "输入" / "world_map.json"

# 26 个二级县在逻辑画布 [0..1000] x [0..600] 上的有机不规则“大圆”中心坐标（中心约 500, 300）
COUNTY_CENTERS: dict[str, tuple[float, float]] = {
    # --- 中央 · 广和府（5县，居大陆正中，四面辐射东西南北四府） ---
    "C_GH_01": (500.0, 298.0),  # 穗县（中央首府五羊）
    "C_GH_02": (435.0, 245.0),  # 南顺县（中西北内河水网）
    "C_GH_03": (585.0, 278.0),  # 莞香县（中东商道门户，东连朝山）
    "C_GH_04": (515.0, 372.0),  # 香山县（中南内湾港，南连雷阳）
    "C_GH_05": (412.0, 342.0),  # 四邑县（中西碉楼防线，西连潘洲）

    # --- 北方 · 嘉应府（5县，北境弧形高原，略呈自然起伏） ---
    "C_JY_01": (502.0, 82.0),   # 梅县（北境首府梅溪）
    "C_JY_02": (378.0, 112.0),  # 忻宁县（西北翼，西连潘洲）
    "C_JY_04": (632.0, 108.0),  # 埔县（东北翼，东连朝山）
    "C_JY_03": (415.0, 174.0),  # 无花县（中北西矿冶要冲，南下广和）
    "C_JY_05": (592.0, 174.0),  # 顺县（中北东温泉高地，南下广和）

    # --- 东方 · 朝山府（6县，东境弧形临海板块） ---
    "C_CS_03": (748.0, 165.0),  # 朝县（东北名窑，北连嘉应）
    "C_CS_06": (845.0, 204.0),  # 陈海县（东北外海侨港）
    "C_CS_02": (752.0, 260.0),  # 孑县（东境腹心枢纽）
    "C_CS_01": (864.0, 298.0),  # 山县（东境首府沧溟，最东大港）
    "C_CS_04": (675.0, 312.0),  # 晋丁县（东境西门盆地，西连广和）
    "C_CS_05": (748.0, 396.0),  # 辉莱县（东南沿海隘口，南连雷阳）

    # --- 南方 · 雷阳府（5县，南境弧形海疆板块） ---
    "C_LY_02": (500.0, 450.0),  # 绥西县（南境北门，北连广和）
    "C_LY_05": (625.0, 466.0),  # 天且县（东南港门，东连朝山）
    "C_LY_04": (375.0, 466.0),  # 怜疆县（西南高地港门，西连潘洲）
    "C_LY_01": (446.0, 534.0),  # 海康县（南境首府雷阳）
    "C_LY_03": (562.0, 540.0),  # 虚文县（最南海丝古港海安）

    # --- 西方 · 潘洲府（5县，西境弧形重工军镇板块） ---
    "C_PZ_01": (262.0, 186.0),  # 言且县（西北云开林地，北连嘉应）
    "C_PZ_02": (212.0, 294.0),  # 高凉县（西境首府宝光，后期最强县）
    "C_PZ_05": (318.0, 296.0),  # 茂县（西境东门油城，东连广和）
    "C_PZ_03": (136.0, 362.0),  # 必县（最西边城，西弧外缘）
    "C_PZ_04": (252.0, 416.0),  # 申白县（西南博贺大港，南连雷阳）
}

# 县内 5 个三级领地相对县中心的紧凑五点偏移（idx 0 为县治，1~4 四向环绕）
LOCAL_OFFSETS: list[tuple[float, float]] = [
    (0.0, 0.0),     # 1号领地：县治中枢
    (0.0, -19.0),   # 2号领地：北翼
    (20.0, -4.0),   # 3号领地：东翼
    (10.0, 18.0),   # 4号领地：南翼
    (-19.0, 6.0),   # 5号领地：西翼
]

# 沿海港口节点（分布于大圆东/南/西三面外缘及中央南口）
COASTAL_PORTS: set[str] = {
    "T_CS_01_1",  # 沧溟（朝山最东主港）
    "T_CS_01_2",  # 归帆（朝山东北外港）
    "T_CS_06_3",  # 侨音（朝山陈海外港）
    "T_CS_05_1",  # 靖海（朝山东南港）
    "T_GH_03_4",  # 蚝冈（广和东水港）
    "T_GH_04_2",  # 伶仃（广和南湾枢纽港）
    "T_GH_04_5",  # 蚝镜（广和南口港）
    "T_GH_05_2",  # 潭江（广和西水港）
    "T_PZ_04_1",  # 博贺（潘洲西南大港）
    "T_PZ_04_2",  # 水东（潘洲内湾港）
    "T_LY_05_1",  # 吴阳（雷阳东南港）
    "T_LY_02_2",  # 江洪（雷阳内海港）
    "T_LY_04_3",  # 安铺（雷阳西南古埠）
    "T_LY_03_1",  # 汉津（雷阳南端海丝港）
    "T_LY_03_3",  # 海安（雷阳最南主港）
}

# 五大一级府首府节点
PREFECTURE_CAPITALS: set[str] = {
    "T_GH_01_1",  # 中央·广和府·穗县·五羊
    "T_CS_01_1",  # 东方·朝山府·山县·沧溟
    "T_PZ_02_1",  # 西方·潘洲府·高凉县·宝光
    "T_JY_01_1",  # 北方·嘉应府·梅县·梅溪
    "T_LY_01_1",  # 南方·雷阳府·海康县·雷阳
}

# 跨县与跨府陆路通道（中央广和十字辐射4府 + 东西南北四府外环互联4组 = 8组跨府咽喉）
INTER_COUNTY_ROADS: list[tuple[str, str, str, str, str]] = [
    # --- 中央 · 广和府内部（5县紧致连通） ---
    ("C_GH_01", "C_GH_02", "RIVER_FERRY", "RIVERBANK", "广佛桑基渡口干道"),
    ("C_GH_01", "C_GH_03", "MAIN_ROAD", "PLAIN", "广莞中东干道"),
    ("C_GH_01", "C_GH_04", "RIVER_FERRY", "RIVERBANK", "广和南下香山官渡"),
    ("C_GH_01", "C_GH_05", "MAIN_ROAD", "PLAIN", "穗城-四邑中枢西道"),
    ("C_GH_02", "C_GH_05", "MAIN_ROAD", "PLAIN", "南顺-四邑西翼官道"),
    ("C_GH_03", "C_GH_04", "RIVER_FERRY", "RIVERBANK", "莞香-香山内湾渡航"),
    ("C_GH_04", "C_GH_05", "MAIN_ROAD", "PLAIN", "香山-四邑南翼干线"),

    # --- 北方 · 嘉应府内部（5县连通） ---
    ("C_JY_01", "C_JY_02", "MAIN_ROAD", "BASIN", "梅兴北弧官道"),
    ("C_JY_01", "C_JY_04", "RIVER_FERRY", "RIVERBANK", "梅州-大埔三江水陆道"),
    ("C_JY_01", "C_JY_03", "HILL_PASS", "FOREST", "梅县-五华山林通道"),
    ("C_JY_01", "C_JY_05", "HILL_PASS", "HIGHLAND", "梅县-丰顺高原隘道"),
    ("C_JY_02", "C_JY_03", "MAIN_ROAD", "FOREST", "兴宁-五华西翼林道"),
    ("C_JY_04", "C_JY_05", "HILL_PASS", "FOREST", "大埔-丰顺东翼林道"),
    ("C_JY_03", "C_JY_05", "HILL_PASS", "HIGHLAND", "五华-丰顺北境横贯道"),

    # --- 东方 · 朝山府内部（6县连通） ---
    ("C_CS_03", "C_CS_06", "RIVER_FERRY", "RIVERBANK", "潮州-澄海江口津渡"),
    ("C_CS_06", "C_CS_01", "RIVER_FERRY", "RIVERBANK", "澄海-汕头东海官渡"),
    ("C_CS_03", "C_CS_02", "MAIN_ROAD", "PLAIN", "潮揭平原驿道"),
    ("C_CS_02", "C_CS_01", "MAIN_ROAD", "PLAIN", "揭汕商贸干线"),
    ("C_CS_02", "C_CS_04", "MAIN_ROAD", "BASIN", "揭阳-普宁盆地官道"),
    ("C_CS_04", "C_CS_05", "HILL_PASS", "PLAIN", "普宁-惠来南岭道"),
    ("C_CS_01", "C_CS_05", "MAIN_ROAD", "RIVERBANK", "汕头-惠来东岸大道"),

    # --- 南方 · 雷阳府内部（5县连通） ---
    ("C_LY_02", "C_LY_04", "MAIN_ROAD", "PLAIN", "遂溪-廉江南西干道"),
    ("C_LY_02", "C_LY_05", "RIVER_FERRY", "RIVERBANK", "遂溪-吴川南东官渡"),
    ("C_LY_02", "C_LY_01", "MAIN_ROAD", "PLAIN", "遂溪-海康雷城大道"),
    ("C_LY_04", "C_LY_01", "HILL_PASS", "HIGHLAND", "廉江-海康西翼高地道"),
    ("C_LY_05", "C_LY_03", "RIVER_FERRY", "RIVERBANK", "吴川-徐闻东南沿海道"),
    ("C_LY_01", "C_LY_03", "MAIN_ROAD", "PLAIN", "海康-徐闻南弧古官道"),

    # --- 西方 · 潘洲府内部（5县连通） ---
    ("C_PZ_01", "C_PZ_02", "HILL_PASS", "FOREST", "信宜-高凉云开山道"),
    ("C_PZ_01", "C_PZ_05", "HILL_PASS", "FOREST", "信宜-茂南东翼林道"),
    ("C_PZ_02", "C_PZ_05", "MAIN_ROAD", "PLAIN", "高凉-茂南郡治大道"),
    ("C_PZ_02", "C_PZ_03", "MAIN_ROAD", "PLAIN", "高凉-化州西翼官道"),
    ("C_PZ_02", "C_PZ_04", "HILL_PASS", "HIGHLAND", "高凉-电白丘陵驿道"),
    ("C_PZ_03", "C_PZ_04", "MAIN_ROAD", "PLAIN", "化州-电白西南连线"),
    ("C_PZ_05", "C_PZ_04", "MAIN_ROAD", "RIVERBANK", "茂南-电白水东商道"),

    # === 跨府战略咽喉（A. 中央广和十字辐射四府：4组共8条） ===
    # 1. 中央广和 <-> 北方嘉应
    ("C_GH_02", "C_JY_03", "HILL_PASS", "FOREST", "【跨府咽喉·中北】南顺-五华北门林道"),
    ("C_GH_03", "C_JY_05", "HILL_PASS", "HIGHLAND", "【跨府咽喉·中北】莞香-丰顺东翼北道"),
    # 2. 中央广和 <-> 东方朝山
    ("C_GH_03", "C_CS_04", "MAIN_ROAD", "PLAIN", "【跨府咽喉·中东】莞香-普宁中东商道"),
    ("C_GH_04", "C_CS_05", "MAIN_ROAD", "RIVERBANK", "【跨府咽喉·中东】香山-惠来南翼走廊"),
    # 3. 中央广和 <-> 南方雷阳
    ("C_GH_04", "C_LY_02", "RIVER_FERRY", "RIVERBANK", "【跨府咽喉·中南】香山-遂溪南渡主线"),
    ("C_GH_05", "C_LY_04", "MAIN_ROAD", "HIGHLAND", "【跨府咽喉·中南】四邑-廉江西翼南道"),
    # 4. 中央广和 <-> 西方潘洲
    ("C_GH_05", "C_PZ_05", "MAIN_ROAD", "PLAIN", "【跨府咽喉·中西】四邑碉楼-茂南西门大道"),
    ("C_GH_02", "C_PZ_05", "HILL_PASS", "HIGHLAND", "【跨府咽喉·中西】南顺-茂南北翼通道"),

    # === 跨府战略咽喉（B. 东西南北四府外环互联：4组共6条） ===
    # 5. 北方嘉应 <-> 东方朝山（东北外环）
    ("C_JY_04", "C_CS_03", "RIVER_FERRY", "RIVERBANK", "【跨府咽喉·东北】大埔-潮州韩江水陆门户"),
    ("C_JY_05", "C_CS_02", "HILL_PASS", "HIGHLAND", "【跨府咽喉·东北】丰顺-揭阳汤坑隘口"),
    # 6. 东方朝山 <-> 南方雷阳（东南外环）
    ("C_CS_05", "C_LY_05", "MAIN_ROAD", "RIVERBANK", "【跨府咽喉·东南】惠来-吴川东南沿海廊道"),
    # 7. 南方雷阳 <-> 西方潘洲（西南外环）
    ("C_LY_04", "C_PZ_04", "MAIN_ROAD", "RIVERBANK", "【跨府咽喉·西南】廉江-电白西南海防走廊"),
    # 8. 西方潘洲 <-> 北方嘉应（西北外环）
    ("C_PZ_01", "C_JY_02", "HILL_PASS", "FOREST", "【跨府咽喉·西北】信宜-兴宁北岭云开古道"),
    ("C_PZ_01", "C_JY_03", "HILL_PASS", "HIGHLAND", "【跨府咽喉·西北】信宜-五华西北高地捷径"),
]

# 环海近海航道（SEA_LANE）：环绕大圆东—南—西三面外海，并连通中央广和南口港（均需 TECH_CUL_MARITIME_EXPLORE）
SEA_LANES: list[tuple[str, str, str]] = [
    # 外环近海接力线（东 -> 东南 -> 南 -> 西南）
    ("T_CS_06_3", "T_CS_01_1", "陈海侨音-山县沧溟东海帆线"),
    ("T_CS_01_1", "T_CS_05_1", "山县沧溟-辉莱靖海东岸航道"),
    ("T_CS_05_1", "T_LY_05_1", "辉莱靖海-天且吴阳东南跨海道"),
    ("T_LY_05_1", "T_LY_03_3", "天且吴阳-虚文海安南东海路"),
    ("T_LY_03_1", "T_LY_04_3", "虚文汉津-怜疆安铺南西海丝道"),
    ("T_LY_04_3", "T_PZ_04_1", "怜疆安铺-申白博贺西南跨海道"),
    # 外环远海快线（长距离侧翼突袭）
    ("T_CS_01_1", "T_LY_03_3", "沧溟-海安东海直抵南海主航线"),
    ("T_LY_03_1", "T_PZ_04_1", "汉津-博贺南海西出快线"),
    ("T_CS_05_1", "T_LY_03_3", "靖海-海安东南远海快线"),
    # 中央广和入海联络航线
    ("T_GH_03_4", "T_CS_05_1", "广和蚝冈-朝山靖海内湾航线"),
    ("T_GH_04_2", "T_LY_05_1", "广和伶仃-雷阳吴阳南湾航线"),
    ("T_GH_04_2", "T_LY_02_2", "广和伶仃-雷阳江洪内海航线"),
    ("T_GH_05_2", "T_PZ_04_1", "广和潭江-潘洲博贺西湾航线"),
]


def euclid(p1: tuple[float, float], p2: tuple[float, float]) -> float:
    return math.hypot(p1[0] - p2[0], p1[1] - p2[1])


def main() -> int:
    th = json.loads(TERRITORY_PATH.read_text(encoding="utf-8"))
    territories = th["territories"]

    by_county: dict[str, list[dict]] = {}
    for t in territories:
        by_county.setdefault(t["county_id"], []).append(t)

    # 1. 构建 130 个地图节点
    nodes: list[dict] = []
    node_pos: dict[str, tuple[float, float]] = {}
    node_meta: dict[str, dict] = {}
    for cid, tlist in by_county.items():
        cx, cy = COUNTY_CENTERS[cid]
        for idx, t in enumerate(tlist):
            ox, oy = LOCAL_OFFSETS[idx]
            x = round(cx + ox, 1)
            y = round(cy + oy, 1)
            tid = t["id"]
            is_port = tid in COASTAL_PORTS
            if tid in PREFECTURE_CAPITALS:
                hub_tier = "PREFECTURE_CAPITAL"
            elif idx == 0:
                hub_tier = "COUNTY_HUB"
            elif is_port:
                hub_tier = "PORT"
            else:
                hub_tier = "STANDARD"
            node = {
                "id": tid,
                "name": t["name"],
                "prefecture_id": t["prefecture_id"],
                "county_id": cid,
                "terrain": t["terrain"],
                "x": x,
                "y": y,
                "hub_tier": hub_tier,
                "is_coastal_port": is_port,
            }
            nodes.append(node)
            node_pos[tid] = (x, y)
            node_meta[tid] = node

    # 2. 构建无向边集合（规范有序去重）
    edges: list[dict] = []
    seen_pairs: set[tuple[str, str]] = set()
    chokepoint_nodes: set[str] = set()

    def add_edge(u: str, v: str, edge_kind: str, road_type: str, terrain: str, unlock_tech: str, note: str, dist_mult: float = 1.0) -> None:
        if u == v:
            return
        pair = (u, v) if u < v else (v, u)
        if pair in seen_pairs:
            return
        seen_pairs.add(pair)
        raw_dist = euclid(node_pos[u], node_pos[v]) * dist_mult
        distance = round(max(18.0, raw_dist), 1)
        edges.append({
            "id": f"E_{len(edges) + 1:03d}",
            "from_territory_id": pair[0],
            "to_territory_id": pair[1],
            "edge_kind": edge_kind,
            "road_type": road_type,
            "distance": distance,
            "battle_terrain": terrain,
            "unlock_tech_id": unlock_tech,
            "is_bidirectional": True,
            "note": note,
        })

    # 2a. 县内 5 领地紧致拓扑（中心连4翼 + 外围环边）
    for cid, tlist in by_county.items():
        ids = [t["id"] for t in tlist]
        for i, j in ((0, 1), (0, 2), (0, 3), (0, 4), (1, 2), (2, 3), (3, 4), (4, 1)):
            u, v = ids[i], ids[j]
            t_u, t_v = node_meta[u]["terrain"], node_meta[v]["terrain"]
            if "HIGHLAND" in (t_u, t_v) or "FOREST" in (t_u, t_v):
                rtype = "HILL_PASS"
                b_ter = "HIGHLAND" if "HIGHLAND" in (t_u, t_v) else "FOREST"
            elif "RIVERBANK" in (t_u, t_v):
                rtype = "RIVER_FERRY"
                b_ter = "RIVERBANK"
            else:
                rtype = "MAIN_ROAD"
                b_ter = t_u
            add_edge(u, v, "LAND", rtype, b_ter, "", f"县内通路({cid})")

    # 2b. 跨县与跨府战略通道：自动挑选两县间欧氏距离最近的边界领地对连接
    for ca, cb, rtype, b_ter, note in INTER_COUNTY_ROADS:
        la = [t["id"] for t in by_county[ca]]
        lb = [t["id"] for t in by_county[cb]]
        _, u, v = min(((euclid(node_pos[a], node_pos[b]), a, b) for a in la for b in lb), key=lambda x: (x[0], x[1], x[2]))
        if "跨府咽喉" in note:
            chokepoint_nodes.add(u)
            chokepoint_nodes.add(v)
        add_edge(u, v, "LAND", rtype, b_ter, "", note)

    for n in nodes:
        if n["id"] in chokepoint_nodes and n["hub_tier"] == "STANDARD":
            n["hub_tier"] = "CHOKEPOINT"

    # 2c. 环海近海航道（绑定 TECH_CUL_MARITIME_EXPLORE，海航外绕系数 1.08）
    for u, v, note in SEA_LANES:
        add_edge(u, v, "SEA_LANE", "COASTAL_SEA", "RIVERBANK", "TECH_CUL_MARITIME_EXPLORE", note, dist_mult=1.08)

    world_map_params = [
        { "id": "protection_default_real_hours", "group": "PROTECTION", "value": 100.0, "unit": "真实小时", "status": "CALIBRATE", "desc": "开局全图和平经济探索保护期默认时长（100真实小时=180,000游戏日=450游戏年；期间玩家与129个AI均禁领地吞并战争，仅防山匪）" },
        { "id": "protection_default_game_days", "group": "PROTECTION", "value": 180000.0, "unit": "游戏日", "status": "FIXED_BASELINE", "desc": "对齐1游戏日=2真实秒换算的默认保护期世界日总数（=100*3600/2）" },
        { "id": "protection_early_break_min_soldiers", "group": "PROTECTION", "value": 50.0, "unit": "人", "status": "CALIBRATE", "desc": "玩家在保护期内主动触发【提前破盾开战】所需最低现役战斗兵人数（且须拥有>=1座兵营；破盾后全图不可逆转入战国时代）" },
        { "id": "march_base_speed_per_day", "group": "MARCH", "value": 20.0, "unit": "距离/游戏日", "status": "CALIBRATE", "desc": "标准步兵编队在平地官道上的基准行军速度（相邻领地距离20~70约需1~3.5游戏日=2~7真实秒）" },
        { "id": "march_speed_mult_light", "group": "MARCH", "value": 1.15, "unit": "倍率", "status": "CALIBRATE", "desc": "轻装/无人高速编队速度倍率（民兵/机械狗/侦察无人机；全军取编队最慢兵种短板速度）" },
        { "id": "march_speed_mult_standard", "group": "MARCH", "value": 1.00, "unit": "倍率", "status": "FIXED_BASELINE", "desc": "常规步兵与战术编队速度倍率（突击/机枪/狙击/反装甲/辅助兵）" },
        { "id": "march_speed_mult_heavy_artillery", "group": "MARCH", "value": 0.75, "unit": "倍率", "status": "CALIBRATE", "desc": "重型火炮编队速度倍率（炮兵/车大炮，含炮兵时拖慢全军行军速度形成配兵权衡）" },
        { "id": "march_speed_mult_war_machine", "group": "MARCH", "value": 0.65, "unit": "倍率", "status": "CALIBRATE", "desc": "终局重甲机械编队速度倍率（战争机器，攻防极强但远征机动最慢）" },
        { "id": "road_cost_mult_main_road", "group": "ROAD", "value": 1.00, "unit": "倍率", "status": "FIXED_BASELINE", "desc": "官道/驿道行军耗时倍率（基准1.0×）" },
        { "id": "road_cost_mult_river_ferry", "group": "ROAD", "value": 1.25, "unit": "倍率", "status": "CALIBRATE", "desc": "津渡/江河渡口行军耗时倍率（渡江耗散+25%）" },
        { "id": "road_cost_mult_hill_pass", "group": "ROAD", "value": 1.45, "unit": "倍率", "status": "CALIBRATE", "desc": "山道/跨府隘口行军耗时倍率（山地翻越+45%，凸显隘口战略纵深）" },
        { "id": "road_cost_mult_coastal_sea", "group": "ROAD", "value": 0.72, "unit": "倍率", "status": "CALIBRATE", "desc": "环海近海航道行军耗时倍率（解锁TECH_CUL_MARITIME_EXPLORE后海运提速，绕开中路与山隘奇袭外港）" },
        { "id": "march_winter_cold_slow_mult", "group": "MARCH", "value": 1.15, "unit": "倍率", "status": "CALIBRATE", "desc": "寒冬/寒冷天气下陆路山道与海路额外行军耗时系数（+15%，与四季天气矩阵联动）" },
        { "id": "march_upkeep_mult", "group": "MARCH", "value": 1.50, "unit": "倍率", "status": "FIXED_BASELINE", "desc": "出征在途每日粮饷消耗倍率（严格对齐战斗v2.2三段消耗锚点口径）" },
        { "id": "march_retreat_speed_bonus", "group": "MARCH", "value": 1.20, "unit": "倍率", "status": "CALIBRATE", "desc": "战败或断粮回撤归建时的行军速度倍率（+20%快速撤回最近己方安全据点）" },
        { "id": "intercept_edge_enabled", "group": "INTERCEPT", "value": 1.0, "unit": "开关", "status": "FIXED_BASELINE", "desc": "启用同边相向行军精确相遇时刻野战拦截（1=开启；按解析解精确排入TaskPipeline，满足T02分段一致）" },
        { "id": "intercept_zoc_blocks_bypass", "group": "INTERCEPT", "value": 1.0, "unit": "开关", "status": "FIXED_BASELINE", "desc": "敌方未拔除的据点/普通军事点产生区域控制ZoC（1=开启；禁止绕过守军直接深入敌后）" },
        { "id": "sea_lane_min_ship_building", "group": "SEA_LANE", "value": 1.0, "unit": "座", "status": "CALIBRATE", "desc": "从己方/盟友海港发起海路出征/海运所需运行中船只建筑下限（小渔船/小商船/现代渔船任一>=1座，且势力已解锁航海志）" },
        { "id": "convoy_base_speed_per_day", "group": "LOGISTICS", "value": 18.0, "unit": "距离/游戏日", "status": "CALIBRATE", "desc": "同势力跨城物资运输车队在平地官道上的基准速度（略慢于标准步兵20；复用WorldMap_Edge与A*寻路）" },
        { "id": "convoy_daily_loss_main_road", "group": "LOGISTICS", "value": 0.015, "unit": "比例/游戏日", "status": "CALIBRATE", "desc": "平时官道运输每日基础途耗率(1.5%/日，按连续指数解析解结算满足T02分段一致)" },
        { "id": "convoy_daily_loss_river_ferry", "group": "LOGISTICS", "value": 0.018, "unit": "比例/游戏日", "status": "CALIBRATE", "desc": "平时津渡/江河渡口运输每日基础途耗率(1.8%/日)" },
        { "id": "convoy_daily_loss_hill_pass", "group": "LOGISTICS", "value": 0.025, "unit": "比例/游戏日", "status": "CALIBRATE", "desc": "平时山道/跨府隘口运输每日基础途耗率(2.5%/日)" },
        { "id": "convoy_daily_loss_coastal_sea", "group": "LOGISTICS", "value": 0.008, "unit": "比例/游戏日", "status": "CALIBRATE", "desc": "解锁【航海志】后环海航道运输每日基础途耗率(0.8%/日，体现海运大宗低损优势)" },
        { "id": "convoy_under_attack_loss_mult", "group": "LOGISTICS", "value": 2.00, "unit": "倍率", "status": "FIXED_BASELINE", "desc": "向正在被攻击的领地/军事点抢运物资时每日途耗放大倍率（固定为正常损耗的2倍）" },
        { "id": "convoy_loss_reduction_cap", "group": "LOGISTICS", "value": 0.70, "unit": "比例上限", "status": "FIXED_BASELINE", "desc": "商贸建筑与物流科技合计途耗减免上限（最高减免70%，保留>=30%残余物理损耗防退化为免费瞬移）" },
        { "id": "convoy_tech_guild_loss_reduce", "group": "LOGISTICS", "value": 0.10, "unit": "减免比例", "status": "CALIBRATE", "desc": "科技【商帮契约与度量衡(TECH_GOV_GUILD)】陆路物资途耗减免(-10%)" },
        { "id": "convoy_tech_ops_loss_reduce", "group": "LOGISTICS", "value": 0.15, "unit": "减免比例", "status": "CALIBRATE", "desc": "科技【运筹学(TECH_MATH_OPERATIONS)】全运输途耗减免(-15%)与运速+10%" },
        { "id": "convoy_tech_dispatch_loss_reduce", "group": "LOGISTICS", "value": 0.15, "unit": "减免比例", "status": "CALIBRATE", "desc": "科技【帝国运筹智能调度(TECH_GOV_INTELL_DISPATCH)】全运输途耗再降(-15%)并支持安全库存线自动发车" },
        { "id": "reinforce_local_point_days", "group": "REINFORCE", "value": 0.50, "unit": "游戏日", "status": "CALIBRATE", "desc": "同一三级领地内部（领地本体<->本领地下属普通军事点）短距调防所需世界日（0.5日=1真实秒）" },
        { "id": "reinforce_mobilize_base_days", "group": "REINFORCE", "value": 1.00, "unit": "游戏日", "status": "CALIBRATE", "desc": "向受攻击据点发出跨城援军时的基础集结动员延迟（防止防守方瞬间秒发援军坑害进攻方）" },
        { "id": "reinforce_mobilize_log_coeff", "group": "REINFORCE", "value": 0.25, "unit": "系数", "status": "CALIBRATE", "desc": "战时援军集结动员规模对数系数：prepDays = base + 0.25 * ln(1 + soldiers / 100)" },
        { "id": "reinforce_arrival_fatigue_days", "group": "REINFORCE", "value": 3.00, "unit": "游戏日", "status": "CALIBRATE", "desc": "跨城援军抵达受攻击据点后的行军疲惫/换防整顿持续日数（且不中途空降插入进行中的BattleTick）" },
        { "id": "reinforce_arrival_morale_penalty", "group": "REINFORCE", "value": -0.15, "unit": "士气修正", "status": "CALIBRATE", "desc": "跨城援军抵达后3日疲惫期内的战斗士气惩罚(-15%，平衡攻守双方体验)" },
        { "id": "intel_scout_floor", "group": "INTEL", "value": 10.0, "unit": "侦查力", "status": "FIXED_BASELINE", "desc": "计算战略侦查比时的防除零保底基值" },
        { "id": "intel_radar_scout_power", "group": "INTEL", "value": 20.0, "unit": "侦查力/座", "status": "CALIBRATE", "desc": "每座运行中雷达(radar)提供的战略侦查力（跨跳覆盖邻近道路敌军调动）" },
        { "id": "intel_drone_scout_power", "group": "INTEL", "value": 1.50, "unit": "侦查力/架", "status": "CALIBRATE", "desc": "前线出征编队每架存活侦察无人机(recon_drone)提供的实时战地侦查穿透力" },
        { "id": "intel_hop_decay_lambda", "group": "INTEL", "value": 0.35, "unit": "1/跳", "status": "CALIBRATE", "desc": "领地雷达跨跳侦查距离衰减系数：S_eff = S_src * exp(-0.35 * hops)（鼓励边境建雷达与随军带无人机）" },
    ]

    # 复用现有 4 档商贸建筑承载跨城资源运输提速与降耗（起/终点取最高运行档位均值）
    logistics_tiers = [
        { "id": "LT_0", "tier_order": 0, "building_id": "", "name": "乡道挑运（无商贸建筑）", "loss_reduce_ratio": 0.00, "speed_bonus_ratio": 0.00, "desc": "未建商贸建筑时仍可发起陆路基础运输，但无降耗与提速加成" },
        { "id": "LT_1", "tier_order": 1, "building_id": "bazaar", "name": "小市集驿传", "loss_reduce_ratio": 0.05, "speed_bonus_ratio": 0.05, "desc": "运行中小市集提供基础车马集散：途耗-5%、运速+5%" },
        { "id": "LT_2", "tier_order": 2, "building_id": "market", "name": "市场商帮车队", "loss_reduce_ratio": 0.12, "speed_bonus_ratio": 0.10, "desc": "运行中市场形成稳定商队网络：途耗-12%、运速+10%" },
        { "id": "LT_3", "tier_order": 3, "building_id": "trade_post", "name": "贸易站干线物流", "loss_reduce_ratio": 0.22, "speed_bonus_ratio": 0.18, "desc": "运行中贸易站建立干线转运仓：途耗-22%、运速+18%" },
        { "id": "LT_4", "tier_order": 4, "building_id": "expo_center", "name": "展览中心现代枢纽", "loss_reduce_ratio": 0.32, "speed_bonus_ratio": 0.28, "desc": "运行中展览中心统筹现代化多式联运：途耗-32%、运速+28%" },
    ]

    # 战略侦查力 4 级分档（对齐战斗 UI v1.1 严守出口脱敏边界，等级越高兵力调动情报越全面）
    intel_tiers = [
        {
            "id": "IT_0",
            "tier_order": 0,
            "code": "INTEL_NONE",
            "name": "战争迷雾（不可见）",
            "min_scout_ratio": 0.00,
            "troop_error_pct": 1.00,
            "eta_error_days": -1.0,
            "reveal_direction": False,
            "reveal_route": False,
            "reveal_unit_types": False,
            "reveal_ranks_officers": False,
            "reveal_convoys": False,
            "desc": "侦查比 < 0.60：完全不可见敌方跨城兵力调动与物资抢运",
        },
        {
            "id": "IT_1",
            "tier_order": 1,
            "code": "INTEL_RUMOR",
            "name": "异动预警（低级情报）",
            "min_scout_ratio": 0.60,
            "troop_error_pct": 0.40,
            "eta_error_days": -1.0,
            "reveal_direction": True,
            "reveal_route": False,
            "reveal_unit_types": False,
            "reveal_ranks_officers": False,
            "reveal_convoys": True,
            "desc": "侦查比 0.60~1.09：仅显示敌军调动大致方向、±40%粗估兵力区间与后勤流动预警，不披露到达时间与兵种",
        },
        {
            "id": "IT_2",
            "tier_order": 2,
            "code": "INTEL_TRACK",
            "name": "轨迹估算（中级情报）",
            "min_scout_ratio": 1.10,
            "troop_error_pct": 0.15,
            "eta_error_days": 1.5,
            "reveal_direction": True,
            "reveal_route": True,
            "reveal_unit_types": True,
            "reveal_ranks_officers": False,
            "reveal_convoys": True,
            "desc": "侦查比 1.10~1.79：揭示起终点、在途道路、±1.5日到达区间、±15%总兵力、前2类主力兵种与车队物资大类（支持围点打援）",
        },
        {
            "id": "IT_3",
            "tier_order": 3,
            "code": "INTEL_FULL",
            "name": "全息穿透（高级情报）",
            "min_scout_ratio": 1.80,
            "troop_error_pct": 0.00,
            "eta_error_days": 0.0,
            "reveal_direction": True,
            "reveal_route": True,
            "reveal_unit_types": True,
            "reveal_ranks_officers": True,
            "reveal_convoys": True,
            "desc": "侦查比 >= 1.80：揭示完整A*路线、精确抵达日、全兵种与4档军阶人数、军官军衔/被动光环与详细运输清单（仍严禁泄露未触发主动技能CD）",
        },
    ]

    out = {
        "version": "1.2",
        "updated_at": "2026-12-31",
        "time_benchmark": {
            "real_seconds_per_game_day": 2.0,
            "world_seconds_per_game_day": 86400,
            "year_game_days": 400,
        },
        "design_notes": {
            "map_prototype": "有机不规则大圆五方大陆格局：中央广和府（四战中枢）、东朝山府、西潘洲府、北嘉应府、南雷阳府，形成中央十字辐射(4组)+外环四方互联(4组)=8组跨府战略网",
            "protection_period": "开局全图默认 100 真实小时（180,000 游戏日）和平经济探索保护期，期间全图 130 势力均禁止领地吞并战争；玩家满足前置后可主动提前破盾，使全图不可逆进入战国时代",
            "sea_lane_rule": "纯陆路子图 100% 连通；13 条环海近海航道覆盖东/南/西三面外海及广和南口港，需势力解锁科技 TECH_CUL_MARITIME_EXPLORE 且出发港有运行中船只建筑方可通行",
            "march_and_intercept": "仅可借道己方/盟友/开放通行领地及宣战敌境；支持确定性 A* 寻路、锚点 1.5x 粮饷、同边相向野战拦截（解析解 T02 分段一致）与敌方据点 ZoC 节点拦截",
            "logistics_and_reinforce": "BL-02B定稿：取消即时直传，同势力跨城资源运输走WorldMap_Edge并按日扣途耗（复用小市集~展览中心+既有科技降耗提速，总减免封顶70%）；受攻击据点允许支援物资(途耗×2.0)与援军(强制真实行军+集结动员延迟+抵达3日-15%疲惫+不可中途插入进行中BattleTick)；战略侦查按4档分级揭示敌方调兵与运输情报",
        },
        "world_map_params": world_map_params,
        "nodes": nodes,
        "edges": edges,
        "logistics_tiers": logistics_tiers,
        "intel_tiers": intel_tiers,
    }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    land_cnt = sum(1 for e in edges if e["edge_kind"] == "LAND")
    sea_cnt = sum(1 for e in edges if e["edge_kind"] == "SEA_LANE")
    print(
        f"已构造大圆世界地图源数据: {OUT_PATH.relative_to(ROOT)}"
        f"（Nodes={len(nodes)}, LandEdges={land_cnt}, SeaLanes={sea_cnt}, "
        f"Params={len(world_map_params)}, LogisticsTiers={len(logistics_tiers)}, IntelTiers={len(intel_tiers)}）"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
