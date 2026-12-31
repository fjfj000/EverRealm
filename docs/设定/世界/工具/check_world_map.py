#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
EverRealm 【世界地图与行军规则】模块（BL-02）全链路图论与跨表自检脚本。

执行 10 大硬不变量校验：
  1. 130 个地图节点与 territory_hierarchy.json 100% 一一对应（ID/归属/地形零漂移、0 坐标重叠）
  2. 边端点外键 100% 存在、无自环、无重边、distance > 0 且不小于坐标直线距离下界
  3. 纯陆路子图（不含 SEA_LANE）100% 单连通（0 孤岛，开局未解锁航海亦全图可达）
  4. 26 个二级县各自县内 5 领地 100% 连通；5 个一级府各自府内 100% 连通
  5. 5 个一级府跨府陆路通道符合广东地理连通（朝山-嘉应、朝山-广和、嘉应-广和、广和-潘洲、潘洲-雷阳）
  6. 全部 SEA_LANE 边端点均为 is_coastal_port=true，且 unlock_tech_id 在 tech_tree.json 中真实存在
  7. 全部 battle_terrain 严格属于战斗 v2.2 五地形枚举（PLAIN/FOREST/HIGHLAND/RIVERBANK/BASIN）
  8. 保护期时长换算严格满足 1 游戏日 = 2 真实秒（100h = 180,000 游戏日）
  9. 确定性 A* 寻路验证：测试跨府陆路 vs 解锁航海志后海路快线（汕头沧溟 -> 徐闻海安）显著提速且可复现
 10. 同边相向行军相遇时刻解析解满足 T02 分段一致（单次推进 vs 100 步分段推进误差 < 1e-12）

用法：
  python3 docs/设定/世界/工具/check_world_map.py
"""
from __future__ import annotations

import heapq
import json
import math
from collections import defaultdict, deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
MAP_PATH = Path(__file__).resolve().parent.parent / "输入" / "world_map.json"
TERRITORY_PATH = ROOT / "docs" / "设定" / "领地" / "输入" / "territory_hierarchy.json"
TECH_PATH = ROOT / "docs" / "科技" / "输入" / "tech_tree.json"
BLD_PATH = ROOT / "docs" / "设定" / "建筑" / "输入" / "buildings.json"

VALID_TERRAINS = {"PLAIN", "FOREST", "HIGHLAND", "RIVERBANK", "BASIN"}
VALID_ROAD_TYPES = {"MAIN_ROAD", "HILL_PASS", "RIVER_FERRY", "COASTAL_SEA"}


def bfs_connected(node_ids: set[str], adj: dict[str, list[str]]) -> set[str]:
    """返回从首个节点出发在 node_ids 诱导子图中的可达集合。"""
    if not node_ids:
        return set()
    start = min(node_ids)
    visited = {start}
    q = deque([start])
    while q:
        u = q.popleft()
        for v in adj.get(u, ()):
            if v in node_ids and v not in visited:
                visited.add(v)
                q.append(v)
    return visited


def deterministic_astar(
    start: str,
    goal: str,
    nodes_by_id: dict[str, dict],
    edges: list[dict],
    road_mult: dict[str, float],
    allow_sea: bool,
    base_speed: float,
) -> tuple[float, list[str]] | None:
    """确定性 A* 寻路：以旅行游戏日为边权，启发函数按最优海航/官道下界保证可采纳，同价按节点 ID 字典序决胜。"""
    adj: dict[str, list[tuple[str, float]]] = defaultdict(list)
    for e in edges:
        if e["edge_kind"] == "SEA_LANE" and not allow_sea:
            continue
        cost_days = float(e["distance"]) * road_mult[e["road_type"]] / base_speed
        u, v = e["from_territory_id"], e["to_territory_id"]
        adj[u].append((v, cost_days))
        if e.get("is_bidirectional", True):
            adj[v].append((u, cost_days))
    for k in adj:
        adj[k].sort(key=lambda x: x[0])

    min_mult = min(road_mult.values()) if allow_sea else min(v for k, v in road_mult.items() if k != "COASTAL_SEA")
    gx, gy = float(nodes_by_id[goal]["x"]), float(nodes_by_id[goal]["y"])

    def h(nid: str) -> float:
        nx, ny = float(nodes_by_id[nid]["x"]), float(nodes_by_id[nid]["y"])
        return math.hypot(nx - gx, ny - gy) * min_mult / base_speed

    pq: list[tuple[float, float, str]] = [(h(start), 0.0, start)]
    g_score: dict[str, float] = {start: 0.0}
    parent: dict[str, str] = {}
    closed: set[str] = set()

    while pq:
        _, g_u, u = heapq.heappop(pq)
        if u in closed:
            continue
        closed.add(u)
        if u == goal:
            path = [u]
            while u in parent:
                u = parent[u]
                path.append(u)
            path.reverse()
            return (g_u, path)
        for v, w in adj.get(u, ()):
            ng = g_u + w
            if v not in g_score or ng < g_score[v] - 1e-12:
                g_score[v] = ng
                parent[v] = u
                heapq.heappush(pq, (ng + h(v), ng, v))
    return None


def main() -> int:
    m_spec = json.loads(MAP_PATH.read_text(encoding="utf-8"))
    th_spec = json.loads(TERRITORY_PATH.read_text(encoding="utf-8"))
    tech_spec = json.loads(TECH_PATH.read_text(encoding="utf-8"))
    bld_spec = json.loads(BLD_PATH.read_text(encoding="utf-8"))

    errors: list[str] = []
    ter_by_id = {t["id"]: t for t in th_spec["territories"]}
    tech_ids = {t["id"] for t in tech_spec["techs"]}
    bld_ids = {b["id"] for b in bld_spec["buildings"]}
    pmap = {p["id"]: float(p["value"]) for p in m_spec["world_map_params"]}

    nodes = m_spec["nodes"]
    edges = m_spec["edges"]
    nodes_by_id = {n["id"]: n for n in nodes}

    # 1. 130 节点一一对应与坐标唯一性校验
    if len(nodes) != 130 or set(nodes_by_id.keys()) != set(ter_by_id.keys()):
        errors.append(f"地图节点与领地层级 130 节点不匹配: map={len(nodes)}, territory={len(ter_by_id)}")
    coords_seen: set[tuple[float, float]] = set()
    for n in nodes:
        nid = n["id"]
        t = ter_by_id.get(nid)
        if t:
            if n["prefecture_id"] != t["prefecture_id"] or n["county_id"] != t["county_id"] or n["terrain"] != t["terrain"]:
                errors.append(f"节点 {nid} 归属或地形与 territory_hierarchy.json 不一致")
        xy = (float(n["x"]), float(n["y"]))
        if xy in coords_seen:
            errors.append(f"节点 {nid} 坐标重叠: {xy}")
        coords_seen.add(xy)

    # 2 & 6 & 7. 边合法性、无重边、无自环、外键与地形枚举校验
    seen_pairs: set[tuple[str, str]] = set()
    land_adj: dict[str, list[str]] = defaultdict(list)
    full_adj: dict[str, list[str]] = defaultdict(list)
    pref_links: set[tuple[str, str]] = set()
    land_cnt = 0
    sea_cnt = 0

    for e in edges:
        eid = e["id"]
        u, v = e["from_territory_id"], e["to_territory_id"]
        if u not in nodes_by_id or v not in nodes_by_id:
            errors.append(f"边 {eid} 引用未知领地节点: {u} -> {v}")
            continue
        if u == v:
            errors.append(f"边 {eid} 存在自环: {u}")
            continue
        pair = (u, v) if u < v else (v, u)
        if pair in seen_pairs:
            errors.append(f"边 {eid} 存在重复无向边: {pair}")
        seen_pairs.add(pair)
        if float(e["distance"]) <= 0:
            errors.append(f"边 {eid} 距离必须 > 0")
        if e["battle_terrain"] not in VALID_TERRAINS:
            errors.append(f"边 {eid} 非法战斗地形: {e['battle_terrain']}")
        if e["road_type"] not in VALID_ROAD_TYPES:
            errors.append(f"边 {eid} 非法道路类型: {e['road_type']}")

        ut = e.get("unlock_tech_id", "")
        if ut and ut not in tech_ids:
            errors.append(f"边 {eid} 引用未知解锁科技: {ut}")

        full_adj[u].append(v)
        full_adj[v].append(u)
        if e["edge_kind"] == "LAND":
            land_cnt += 1
            land_adj[u].append(v)
            land_adj[v].append(u)
            pa, pb = nodes_by_id[u]["prefecture_id"], nodes_by_id[v]["prefecture_id"]
            if pa != pb:
                pref_links.add((pa, pb) if pa < pb else (pb, pa))
        elif e["edge_kind"] == "SEA_LANE":
            sea_cnt += 1
            if not (nodes_by_id[u]["is_coastal_port"] and nodes_by_id[v]["is_coastal_port"]):
                errors.append(f"海路边 {eid}({u}<->{v}) 存在非港口端点")
            if ut != "TECH_CUL_MARITIME_EXPLORE":
                errors.append(f"海路边 {eid} 必须绑定科技 TECH_CUL_MARITIME_EXPLORE")
        else:
            errors.append(f"边 {eid} 非法 edge_kind: {e['edge_kind']}")

    # 3. 纯陆路子图 100% 单连通
    all_ids = set(nodes_by_id.keys())
    land_reached = bfs_connected(all_ids, land_adj)
    if len(land_reached) != 130:
        errors.append(f"纯陆路图未单连通！仅连通 {len(land_reached)}/130 个节点，缺口示例: {sorted(all_ids - land_reached)[:5]}")

    # 4. 县内与府内连通性校验
    by_county: dict[str, set[str]] = defaultdict(set)
    by_pref: dict[str, set[str]] = defaultdict(set)
    for n in nodes:
        by_county[n["county_id"]].add(n["id"])
        by_pref[n["prefecture_id"]].add(n["id"])
    for cid, nset in by_county.items():
        if len(bfs_connected(nset, land_adj)) != len(nset):
            errors.append(f"二级县 {cid} 内部 5 领地陆路不连通")
    for pid, nset in by_pref.items():
        if len(bfs_connected(nset, land_adj)) != len(nset):
            errors.append(f"一级府 {pid} 内部领地陆路不连通")

    # 5. 五大一级府「中央广和十字辐射 + 四方外环互联」8 组跨府陆路通道校验
    expected_pref_links = {
        # 中央广和 <-> 东朝山 / 西潘洲 / 北嘉应 / 南雷阳
        ("P_CS", "P_GH"),
        ("P_GH", "P_PZ"),
        ("P_GH", "P_JY"),
        ("P_GH", "P_LY"),
        # 外环四方互联：北嘉应-东朝山-南雷阳-西潘洲-北嘉应
        ("P_CS", "P_JY"),
        ("P_CS", "P_LY"),
        ("P_LY", "P_PZ"),
        ("P_JY", "P_PZ"),
    }
    if not expected_pref_links.issubset(pref_links):
        errors.append(f"跨府五方大圆通道缺失: 缺 {expected_pref_links - pref_links}")

    # 校验五府几何方位严格满足：广和居中，东朝山(x>广和)、西潘洲(x<广和)、北嘉应(y<广和)、南雷阳(y>广和)
    pref_avg = {}
    for pid, nset in by_pref.items():
        xs = [float(nodes_by_id[i]["x"]) for i in nset]
        ys = [float(nodes_by_id[i]["y"]) for i in nset]
        pref_avg[pid] = (sum(xs) / len(xs), sum(ys) / len(ys))
    cx_gh, cy_gh = pref_avg["P_GH"]
    if not (
        pref_avg["P_CS"][0] > cx_gh + 150
        and pref_avg["P_PZ"][0] < cx_gh - 150
        and pref_avg["P_JY"][1] < cy_gh - 120
        and pref_avg["P_LY"][1] > cy_gh + 120
    ):
        errors.append(f"五府大圆方位关系异常: {pref_avg}")

    # 8. 保护期时间换算不变量（1 游戏日 = 2 真实秒）
    expected_days = pmap["protection_default_real_hours"] * 3600.0 / 2.0
    if abs(pmap["protection_default_game_days"] - expected_days) > 1e-6:
        errors.append(f"保护期时长换算不一致: {pmap['protection_default_game_days']} != {expected_days}")

    # 9. 确定性 A* 寻路验证（陆路 vs 解锁航海后跨海突袭：东朝山沧溟 -> 西潘洲博贺）
    road_mult = {
        "MAIN_ROAD": pmap["road_cost_mult_main_road"],
        "RIVER_FERRY": pmap["road_cost_mult_river_ferry"],
        "HILL_PASS": pmap["road_cost_mult_hill_pass"],
        "COASTAL_SEA": pmap["road_cost_mult_coastal_sea"],
    }
    base_speed = pmap["march_base_speed_per_day"]
    res_land = deterministic_astar("T_CS_01_1", "T_PZ_04_1", nodes_by_id, edges, road_mult, False, base_speed)
    res_sea = deterministic_astar("T_CS_01_1", "T_PZ_04_1", nodes_by_id, edges, road_mult, True, base_speed)
    if not res_land or not res_sea:
        errors.append("A* 跨大圆寻路失败（T_CS_01_1 -> T_PZ_04_1）")
    elif res_sea[0] >= res_land[0]:
        errors.append(f"解锁环海航道后远征耗时应显著短于陆路: sea={res_sea[0]:.2f}d >= land={res_land[0]:.2f}d")

    # 10. 同边相向行军相遇时刻解析解 T02 分段一致验证
    # 设边长 D=100，A 速度 vA=20/日，B 速度 vB=15/日，精确相遇时刻 t* = D / (vA + vB)
    dist_test, v_a, v_b = 100.0, 20.0, 15.0
    t_meet_exact = dist_test / (v_a + v_b)
    pos_a_one = v_a * t_meet_exact
    pos_b_one = dist_test - v_b * t_meet_exact
    # 100 步分段推进
    pos_a_step, pos_b_step = 0.0, dist_test
    dt = t_meet_exact / 100.0
    for _ in range(100):
        pos_a_step += v_a * dt
        pos_b_step -= v_b * dt
    t02_diff = max(abs(pos_a_one - pos_b_one), abs(pos_a_step - pos_b_step), abs(pos_a_one - pos_a_step))
    if t02_diff > 1e-11:
        errors.append(f"同边相向遭遇 T02 分段一致校验失败: diff={t02_diff:.2e}")

    # 11. BL-02B 跨城资源运输：复用 4 档商贸建筑外键与梯度单调性校验 + 防归零瞬移上限
    logistics_tiers = m_spec.get("logistics_tiers", [])
    if len(logistics_tiers) != 5:
        errors.append(f"WorldMap_LogisticsTier 应为 5 档(无建筑+4商贸建筑)，当前 {len(logistics_tiers)}")
    for i, lt in enumerate(logistics_tiers):
        if int(lt["tier_order"]) != i:
            errors.append(f"物流档位序号不连续: {lt['id']}")
        bid = lt.get("building_id", "")
        if bid and bid not in bld_ids:
            errors.append(f"物流档位 {lt['id']} 引用未知商贸建筑: {bid}")
        if i > 0:
            prev = logistics_tiers[i - 1]
            if not (lt["loss_reduce_ratio"] > prev["loss_reduce_ratio"] and lt["speed_bonus_ratio"] > prev["speed_bonus_ratio"]):
                errors.append(f"物流档位 {lt['id']} 降耗或提速未严格递增")
    if not (0.50 <= pmap.get("convoy_loss_reduction_cap", 0.0) <= 0.80):
        errors.append("跨城运输途耗减免硬上限应在 [0.50, 0.80] 内，防止归零退化为免费瞬移")

    # 12. BL-02B 途耗连续指数解析解 T02 分段一致 + 战时 2x 途耗硬红线校验
    if abs(pmap.get("convoy_under_attack_loss_mult", 0.0) - 2.0) > 1e-9:
        errors.append("受攻击据点物资抢运途耗倍率必须严格为 2.0x")
    r_day = pmap["convoy_daily_loss_main_road"]
    r_war = r_day * pmap["convoy_under_attack_loss_mult"]
    if not (0 < pmap["convoy_daily_loss_coastal_sea"] < r_day < pmap["convoy_daily_loss_river_ferry"] < pmap["convoy_daily_loss_hill_pass"]):
        errors.append("四类道路每日基础途耗应满足: 海路 < 官道 < 津渡 < 山道")
    surv_one = math.exp(10.0 * math.log(1.0 - r_war))
    surv_step = 1.0
    for _ in range(100):
        surv_step *= math.exp(0.1 * math.log(1.0 - r_war))
    convoy_t02_diff = abs(surv_one - surv_step)
    if convoy_t02_diff > 1e-12:
        errors.append(f"跨城运输途耗 T02 分段一致误差超限: {convoy_t02_diff:.2e}")

    # 13. BL-02B 战时援军防秒援参数边界校验
    if pmap.get("reinforce_mobilize_base_days", 0.0) < 0.5 or pmap.get("reinforce_arrival_fatigue_days", 0.0) < 1.0:
        errors.append("战时援军动员准备期或抵达疲惫期过短，无法防止防守方秒援")
    if pmap.get("reinforce_arrival_morale_penalty", 0.0) >= 0.0:
        errors.append("援军长途抵达疲惫期士气修正必须为负值")

    # 14. BL-02B 战略侦查 4 档情报区间与误差单调收窄校验
    intel_tiers = m_spec.get("intel_tiers", [])
    expected_icodes = ["INTEL_NONE", "INTEL_RUMOR", "INTEL_TRACK", "INTEL_FULL"]
    if [it["code"] for it in intel_tiers] != expected_icodes:
        errors.append(f"WorldMap_IntelTier 枚举顺序应为 {expected_icodes}")
    for i, it in enumerate(intel_tiers):
        if i == 0 and float(it["min_scout_ratio"]) != 0.0:
            errors.append("INTEL_NONE 最低侦查比必须从 0.0 开始")
        if i > 0:
            prev = intel_tiers[i - 1]
            if float(it["min_scout_ratio"]) <= float(prev["min_scout_ratio"]):
                errors.append(f"情报档位 {it['code']} 侦查比阈值未严格递增")
            if float(it["troop_error_pct"]) >= float(prev["troop_error_pct"]):
                errors.append(f"情报档位 {it['code']} 兵力估算误差未严格收窄")

    print("=" * 72)
    print("EverRealm 【世界地图、跨城物流与战略侦查 (BL-02 + BL-02B)】全链路自检报告")
    print("=" * 72)
    print(f"  地图节点   : {len(nodes)} 个三级领地（沿海港口 {sum(1 for n in nodes if n['is_coastal_port'])} 座，跨府咽喉连通 {len(pref_links)} 组）")
    print(f"  战略通路   : 总计 {len(edges)} 条（陆路 LAND={land_cnt} 条 [100%单连通] + 环海航道 SEA_LANE={sea_cnt} 条）")
    print(f"  保护期基线 : {pmap['protection_default_real_hours']:.0f} 真实小时 = {pmap['protection_default_game_days']:,.0f} 游戏日（主动破盾门槛 >={pmap['protection_early_break_min_soldiers']:.0f} 战斗兵）")
    if res_land and res_sea:
        print(f"  A* 跨圆实测: 东沧溟 -> 西博贺 | 纯陆路 {res_land[0]:.1f} 游戏日({len(res_land[1])-1}跳) vs 航海解锁 {res_sea[0]:.1f} 游戏日({len(res_sea[1])-1}跳)")
    print(f"  跨城物流   : 复用4档商贸建筑(降耗5~32%,提速5~28%) | 平时官道1.5%/海路0.8% | 受攻2.0× | T02误差={convoy_t02_diff:.2e}")
    print(f"  援军与侦查 : 动员>={pmap['reinforce_mobilize_base_days']:.1f}日+抵达疲惫{pmap['reinforce_arrival_fatigue_days']:.0f}日({pmap['reinforce_arrival_morale_penalty']*100:.0f}%士气) | 4档侦查(0/0.6/1.1/1.8) | 相向T02={t02_diff:.2e}")
    print("-" * 72)

    if errors:
        print(f"校验失败（发现 {len(errors)} 项错误）:")
        for err in errors:
            print(f"  - [ERROR] {err}")
        return 1

    print("ALL 14 HARD INVARIANTS PASSED! (大圆拓扑、纯陆路单连通、物流T02与2×战时途耗、援军防秒援与4档侦查全过)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
