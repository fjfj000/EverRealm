# -*- coding: utf-8 -*-
"""生成全部具体 NPC：家族、在任贵族、候补精英。

数据来源三处，各管一段：
  - 十国行政区划.xlsx：确定有哪些职位（君主/郡/县/要塞）与它们的兵力人口
  - 领主与家族.json：确定每国家族数、家族构成、人格系数
  - 数值库.json：提供姓名用字、五维区间、人格权重、生成参数

输出 产出/NPC名录.xlsx（给人看）与 产出/npc.json（给程序用）。
固定随机种子，重复运行结果一致。改 数值库.json 里的种子会重刷全部 NPC。
"""
import hashlib
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
# 规范写表库。
CONFIG_LIB = Path(__file__).resolve().parents[4] / "tools" / "config" / "lib"
if str(CONFIG_LIB) not in sys.path:
    sys.path.insert(0, str(CONFIG_LIB))
DOCS = ROOT.parents[1]
REALM = DOCS / "country" / "行政区域" / "产出" / "十国行政区划.xlsx"
FEATURE = DOCS / "country" / "行政区域" / "特征" / "国家特征.json"
FAMILY = ROOT / "输入" / "领主与家族.json"
VALUES = ROOT / "输入" / "数值库.json"
# 优先读 xlsx（单一数据源）。找不到才回退 JSON。
CONFIG_ROOT = Path(__file__).resolve().parents[4] / "config"
VALUES_XLSX = CONFIG_ROOT / "NobleValues.xlsx"
FAMILY_XLSX = CONFIG_ROOT / "Noble.xlsx"
OUT_XLSX = ROOT / "产出" / "NPC名录.xlsx"
OUT_JSON = ROOT / "产出" / "npc.json"

INK = "1F2A36"
TITLE_FILL = "28333E"
ALT_FILL = "F4F6F8"
LINE = "C7D0D8"
STAR_FILL = "F8E6DF"
ZH_FONT = "微软雅黑"

thin = Side(style="thin", color=LINE)
BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)

# 职位显示顺序与贵族层。
LEVEL_ORDER = ["君主", "郡守", "京县县长", "郡县县长", "要塞守将"]
# 区划表只给「东方」这种方位，数值库按「东方·夷」分库，这里统一映射。
DIRECTION_KEY = {
    "东方": "东方·夷",
    "南方": "南方·蛮",
    "西方": "西方·戎",
    "北方": "北方·狄",
    "中原": "中央·华夏",
}


def direction_key(value):
    return DIRECTION_KEY.get(value, value)


def stable_id(prefix, country, position, place):
    """按「国家 + 职位 + 任职地」生成稳定 id。

    为什么不用序号：序号依赖遍历顺序，改一个生成参数（种子、女性比例）
    全部 id 都会变，人工覆盖表立刻失效。
    用位置做键，只要这个人还在同一个位置，id 就不变。
    取 sha1 前 8 位，冲突概率对几百个 NPC 可以忽略。
    """
    key = "{0}|{1}|{2}".format(country, position, place)
    digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:8].upper()
    return "{0}{1}".format(prefix, digest)
BIG_NOBLE = {"君主", "郡守"}


def attach_surname_map(values):
    """把 ClanSurname 表挂进 values，供 build_people 取用。

    load_noble_values 不认这张表，因为它是新加的，这里补一步。
    """
    if VALUES_XLSX.exists():
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "tools" / "config" / "lib"))
            from read_spec import read_tables_from_xlsx

            tables = read_tables_from_xlsx(VALUES_XLSX)
            values["_姓表"] = {
                r.get("bloc") or r.get("方位"): r.get("surname") or r.get("姓")
                for r in tables.get("ClanSurname", [])
            }
        except Exception:
            values["_姓表"] = {}
    return values


def load_inputs():
    """读生成器输入。优先 xlsx，回退 JSON。"""
    if VALUES_XLSX.exists():
        sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "docs" / "country" / "行政区域" / "工具"))
        from load_from_xlsx import load_noble_values

        print("输入：", VALUES_XLSX.name)
        return load_noble_values(VALUES_XLSX), load_json(FAMILY)
    print("输入：数值库.json（xlsx 不存在，回退）")
    return load_json(VALUES), load_json(FAMILY)


def load_json(path):
    with Path(path).open(encoding="utf-8") as handle:
        return json.load(handle)


def load_positions():
    """从区划表读出全部职位。京县与郡县按编号区分：京畿下的县编号含 .jx.。"""
    wb = load_workbook(REALM, data_only=True)
    rows = []
    for sheet in ("郡与京畿", "县与要塞"):
        ws = wb[sheet]
        header = [c.value for c in ws[1]]
        index = {name: i for i, name in enumerate(header)}
        for row in ws.iter_rows(min_row=2, values_only=True):
            rows.append({key: row[i] for key, i in index.items()})

    positions = []
    for row in rows:
        level = row["级别"]
        if level == "京畿":
            kind = "君主"
        elif level == "郡":
            kind = "郡守"
        elif level == "要塞":
            kind = "要塞守将"
        elif level == "县":
            kind = "京县县长" if ".jx." in str(row["编号"]) else "郡县县长"
        else:
            continue
        positions.append({
            "国家": row["国家"],
            "方位": row["方位"],
            "级别": level,
            "职位": kind,
            "编号": row["编号"],
            "地名": row["名称"],
            "人口": row["人口"],
            "兵力": row["兵力"],
            "经济": row["经济"],
            "建筑": row["建筑"],
            "上级": parent_of(row["编号"]),
        })
    return positions


def parent_of(node_id):
    """从编号推上级：G9.3.2 的上级是 G9.3，G9.jx.1 的上级是 G9.jx。"""
    parts = str(node_id).split(".")
    if len(parts) <= 2:
        return ""
    return ".".join(parts[:-1])


def pick_family_names(values, direction, count, avoid):
    """按方位取家族名，去掉和国名、地名、已用名撞的。

    池子不够时用「姓 + 家 / 氏 / 门 / 堂」兜底。兜底必须能确定结束：
    先把所有候选拼好，再按需取前 count 个，不做无限 while。
    """
    key = direction_key(direction)
    pool = [name for name in values["家族名库"].get(key, []) if name not in avoid]
    random.shuffle(pool)
    picked = pool[:count]
    if len(picked) >= count:
        return picked
    # 兜底：用该方位的姓氏库取单字。
    # 注意这里只返回氏的字，不加「氏」后缀——调用方会统一加，
    # 两边都加会得到「朔氏氏」。
    surnames = values["姓氏库"].get(key, [])
    extra = []
    for surname in surnames:
        if surname in avoid or surname in picked or surname in extra:
            continue
        extra.append(surname)
    picked.extend(extra[: count - len(picked)])
    # 仍不足时（极端情况），加序号保证长度正确。
    index = 1
    while len(picked) < count:
        base = surnames[index % len(surnames)] if surnames else direction.split("·")[0]
        candidate = "{0}{1}".format(base, index)
        if candidate not in picked:
            picked.append(candidate)
        index += 1
    return picked


def roll_stat(rng, low, high, weight=1.0, extra=1.0):
    """区间内掷一个值，乘家族权重和平民加成，最后夹回 1..100。"""
    base = rng.randint(low, high)
    value = int(round(base * weight * extra))
    return max(1, min(100, value))


def weighted_choice(rng, mapping):
    total = sum(mapping.values())
    point = rng.uniform(0, total)
    upto = 0.0
    for key, weight in mapping.items():
        upto += weight
        if point <= upto:
            return key
    return list(mapping)[-1]


def adjust_personality_weights(weights, bias):
    """把方位偏好的模板权重放大，让各国人格有倾向。"""
    result = dict(weights)
    for name in bias:
        if name in result:
            result[name] = result[name] * 3
    return result


def make_name(rng, shi, given_pool, used):
    """按「氏 + 名」生成姓名。

    先秦惯例：男子称氏不称姓。氏标宗族，所以同一家族的人共用同一个氏，
    一眼能看出是一族。姓存进数据但不入名。

    同国内不重名。掷 60 次仍重名时加天干尾字兜底，保证一定能返回。
    """
    for _ in range(60):
        name = shi + rng.choice(given_pool)
        if name not in used:
            used.add(name)
            return name
    # 兜底：双字名 + 天干尾字。
    stems = "甲乙丙丁戊己庚辛壬癸"
    for stem in stems:
        for _ in range(20):
            name = shi + rng.choice(given_pool) + stem
            if name not in used:
                used.add(name)
                return name
    # 极端情况：加数字后缀。
    index = len(used) + 1
    while True:
        name = "{0}{1}{2}".format(shi, rng.choice(given_pool), index)
        if name not in used:
            used.add(name)
            return name
        index += 1


def plain_name(rng, male_pool, female_pool, is_female, used):
    """平民出身的名字：无氏，只称名。

    平民没有宗族标识，但重名仍要避免，所以加个姓氏库里的字做区分。
    """
    given_pool = female_pool if is_female else male_pool
    for _ in range(60):
        name = rng.choice(given_pool)
        if name not in used:
            used.add(name)
            return name
    # 兜底：双字名。
    for _ in range(60):
        name = rng.choice(given_pool) + rng.choice(given_pool)
        if name not in used:
            used.add(name)
            return name
    index = len(used) + 1
    while True:
        name = rng.choice(given_pool) + str(index)
        if name not in used:
            used.add(name)
            return name
        index += 1


def build_people(rng, positions, families, values, bias_by_bloc):
    """生成在任者。每个职位一人，职位与家族按家族实力分配。"""
    # 方位 → 姓。同方位共用一个姓，表示同源血缘。
    surname_by_bloc = values.get("_姓表") or {}
    stats_by_position = {r["职位"]: r for r in values["五维区间"]}
    core_by_position = {r["职位"]: r for r in values["忠诚野心能力"]}
    age_by_position = {r["职位"]: r for r in values["年龄"]}
    persona_by_position = {r["职位"]: r for r in values["人格权重"]}
    tendency = {r["倾向"]: r for r in values["家族倾向"]}
    params = {r["项"]: r["值"] for r in values["生成参数"]}

    # 姓名池按方位分，避免东方人用北方字。
    surname_pool = values["姓氏库"]
    male_pool = values["名库"]
    female_pool = values["女性名库"]

    used_names = defaultdict(set)
    people = []
    seq = 0
    for position in positions:
        country = position["国家"]
        direction = position["方位"]
        kind = position["职位"]
        fam = families[country]
        # 家族按「该家族已占职位数 / 应得份额」挑，防止一家独吞。
        assigned = assign_family(position, fam, people)
        tendency_name = fam["名单"][assigned]["倾向"]
        # 外戚是角色，不是实力倾向，按均衡处理。
        if tendency_name not in tendency:
            tendency_name = "均衡"
        weight = tendency[tendency_name]["权重"]
        is_female = rng.random() < params["女性占比"]
        seq += 1
        spec = stats_by_position[kind]
        core = core_by_position[kind]
        age = age_by_position[kind]
        persona_weights = persona_by_position[kind]["权重"]
        persona = weighted_choice(
            rng, adjust_personality_weights(persona_weights, bias_by_bloc.get(direction, []))
        )
        # 平民出身控制在「每国 2 人」左右，全国约 20 人。
        target_civilian = int(round(len(positions) * params["平民出身占比"]))
        current_civilian = sum(1 for p in people if p.get("出身") == "平民")
        eligible = kind in ("京县县长", "郡县县长", "要塞守将")
        civilian = eligible and current_civilian < target_civilian and rng.random() < 0.32
        extra = 1.2 if civilian else 1.0
        if civilian:
            persona = rng.choice(
                ["正直", "质朴", "沉毅", "狡诈", "聪慧", "凉薄"]
            )
        # 氏：家族名去掉「氏」字。同一家族的人共用同一个氏。
        clan_name = fam["名单"][assigned]["名称"]
        shi = clan_name[:-1] if clan_name.endswith("氏") else clan_name
        # 姓：按方位定，表示同源血缘。存进数据但不入名。
        surname = surname_by_bloc.get(direction_key(direction), "")
        if civilian:
            # 平民无氏，只称名。
            name = plain_name(
                rng,
                male_pool[direction_key(direction)],
                female_pool[direction_key(direction)],
                is_female,
                used_names[country],
            )
            shi = ""
            surname = ""
        else:
            name = make_name(
                rng,
                shi,
                female_pool[direction_key(direction)] if is_female else male_pool[direction_key(direction)],
                used_names[country],
            )
        person = {
            # 用节点编号做键：同一个郡可能有多个「XX要塞」，地名会重名，
            # 只有区划表里的节点编号（如 G5.4.ys2）是唯一且稳定的。
            "编号": stable_id("N", country, kind, position["编号"]),
            "姓名": name,
            "姓": surname,
            "氏": shi,
            "性别": "女" if is_female else "男",
            "年龄": rng.randint(age["区间"][0], age["区间"][1]),
            "国家": country,
            "方位": direction,
            "职位": kind,
            "任职地": position["地名"],
            "上级编号": position["编号"],
            # 平民不属任何宗族。原家族位置记作「举荐」，表示谁把他推上来的。
            "家族": "" if civilian else fam["名单"][assigned]["名称"],
            "举荐": fam["名单"][assigned]["名称"] if civilian else "",
            "家族倾向": tendency_name,
            "出身": "平民" if civilian else "贵族",
            "人格": persona,
            "力量": roll_stat(rng, *spec["力量"], weight["力量"], extra),
            "敏捷": roll_stat(rng, *spec["敏捷"], weight["敏捷"], extra),
            "智力": roll_stat(rng, *spec["智力"], weight["智力"], extra),
            "情商": roll_stat(rng, *spec["情商"], weight["情商"], extra),
            "幸运": roll_stat(rng, *spec["幸运"], weight["幸运"], extra),
            "忠诚": 0 if kind == "君主" else rng.randint(core["忠诚"][0], core["忠诚"][1]),
            "野心": rng.randint(core["野心"][0], core["野心"][1]),
            "能力": rng.randint(core["能力"][0], core["能力"][1]),
            "部曲": retinue(rng, position, values),
            "状态": "在任",
        }
        if civilian:
            person["忠诚"] = min(100, person["忠诚"] + 10)
        people.append(person)
        fam["名单"][assigned]["在任"].append(person["编号"])
    return people


def family_rank(role, active_count, total_positions):
    """判定家族地位等级。

    三级：
     公族  皇族。君主所出，独占京畿与宗庙。
     世卿  外戚与实权大族。在任职位数达到该国均值以上。
     庶族  其余家族。人数少、职位边缘。

    依据是「角色优先、实权为辅」：皇族必定公族，外戚至少世卿，
    其余按实占职位数分。这样地位与权力对得上，不出现
    「名义皇族只有两个县长」这种事。
    """
    if role == "皇族":
        return "公族"
    if role == "外戚":
        return "世卿"
    # 其余家族按实占职位数分。
    # 阈值取该国平均每家族职位数的 1.2 倍：
    # 一国 17 个职位分给 4 个家族，均值约 4.25，过线者算世卿，
    # 达不到的是庶族——这类家族通常只占要塞或边县。
    threshold = total_positions / 3.0 * 1.2
    return "世卿" if active_count >= threshold else "庶族"


def assign_family(position, fam, people):
    """挑一个家族：先看谁占得少，同分则皇族优先。"""
    counts = [len(member["在任"]) for member in fam["名单"]]
    kind = position["职位"]
    # 君主必出自皇族，这是家族制度的地基，不参与按人数均摊。
    if kind == "君主":
        for index, member in enumerate(fam["名单"]):
            if member["角色"] == "皇族":
                return index
        return 0
    # 京县归皇族与外戚优先；要塞归军事倾向优先。
    order = list(range(len(fam["名单"])))
    if kind == "京县县长":
        order.sort(key=lambda i: (counts[i], 0 if fam["名单"][i]["角色"] in ("皇族", "外戚") else 1))
    elif kind == "要塞守将":
        order.sort(key=lambda i: (counts[i], 0 if fam["名单"][i]["倾向"] == "军事" else 1))
    else:
        order.sort(key=lambda i: counts[i])
    return order[0]


def retinue(rng, position, values):
    """部曲 = 该地常备 × 职位比例 × 随机。

    注意区划表里郡的兵力是下辖县之和，不是郡本级驻军。直接乘会得到
    十几万部曲，远超设计意图。郡本级按「下辖县平均兵力」估算，
    即该郡兵力 ÷ 县数。县和要塞本来就是本级数据，直接用。
    """
    base = {r["职位"]: r["比例"] for r in values["部曲基准"]}[position["职位"]]
    ratio = rng.uniform(0.85, 1.15)
    troops = position["兵力"]
    if position["职位"] == "郡守":
        # 郡兵力 ÷ 4（每郡约 2 县 + 京畿另算），得到郡本级量级。
        troops = troops / 4.0
    elif position["职位"] == "君主":
        # 京畿本身就是本级，不折算。
        troops = troops
    return max(0, int(round(troops * base * ratio)))


def build_reserves(rng, positions, families, people, values):
    """候补精英：总数 = 职位 × 倍数 − 在任数，按家族份额分摊。"""
    surname_by_bloc = values.get("_姓表") or {}
    params = {r["项"]: r["值"] for r in values["生成参数"]}
    target = int(round(len(positions) * params["精英池倍数"]))
    need = target - len(people)
    if need <= 0:
        return []
    surnames = values["姓氏库"]
    male_pool = values["名库"]
    female_pool = values["女性名库"]
    used_names = defaultdict(set)
    for person in people:
        used_names[person["国家"]].add(person["姓名"])
    persona_by_position = {r["职位"]: r["权重"] for r in values["人格权重"]}
    reserves = []
    seq = 0
    # 轮流给每个国家补人，保证不是某国独占。
    countries = sorted(families)
    round_index = 0
    while len(reserves) < need:
        for country in countries:
            if len(reserves) >= need:
                break
            fam = families[country]
            direction = fam["方位"]
            member = fam["名单"][round_index % len(fam["名单"])]
            kind = rng.choice(["郡守", "京县县长", "郡县县长", "要塞守将"])
            is_female = rng.random() < params["女性占比"]
            key = direction_key(direction)
            # 候补也按「氏 + 名」，氏来自所属家族。
            clan_name = member["名称"]
            shi = clan_name[:-1] if clan_name.endswith("氏") else clan_name
            surname = surname_by_bloc.get(key, "")
            name = make_name(
                rng, shi,
                female_pool[key] if is_female else male_pool[key],
                used_names[country],
            )
            seq += 1
            # 候补没有任职地，用「国家 + 家族 + 家族内序位」做稳定键。
            # 家族内序位按该家族已生成的候补数算，不依赖全局遍历顺序。
            slot = len(member["候补"]) + 1
            reserves.append({
                "编号": stable_id("R", country, member["名称"], "slot{0}".format(slot)),
                "姓名": name,
                "性别": "女" if is_female else "男",
                "年龄": rng.randint(22, 40),
                "国家": country,
                "方位": direction,
                "候选职位": kind,
                "姓": surname,
                "氏": shi,
                "家族": member["名称"],
                "家族倾向": member["倾向"],
                "人格": weighted_choice(rng, persona_by_position[kind]),
                "状态": "候补",
            })
            member["候补"].append(reserves[-1]["编号"])
        round_index += 1
        if round_index > 200:
            break
    return reserves


def build_families(countries, positions, values):
    """按国家建家族。名称按方位的家族名库取，避让国名与地名。"""
    plan = {r["国家"]: r for r in values["家族数"]}
    place_names = defaultdict(set)
    for position in positions:
        place_names[position["国家"]].add(position["地名"])
        for part in str(position["地名"]).split("·"):
            place_names[position["国家"]].add(part)

    families = {}
    used_family_names = set()  # 跨国家全局去重，避免同方位两国抽到同名家族
    for country in countries:
        info = plan.get(country)
        if not info:
            continue
        direction = next(p["方位"] for p in positions if p["国家"] == country)
        avoid = place_names[country] | {country.split(" ")[-1]} | used_family_names
        names = pick_family_names(values, direction, info["家族数"], avoid)
        used_family_names.update(names)
        members = []
        for i, role in enumerate(info["构成"]):
            name = names[i]
            members.append({
                "名称": name + "氏",
                "角色": role,
                "倾向": role if role != "皇族" else "均衡",
                "在任": [],
                "候补": [],
            })
        families[country] = {"方位": direction, "名单": members}
    return families


def build_households(families):
    """家族总览：在任数、候补数、地位等级。"""
    rows = []
    for country, info in sorted(families.items()):
        count = len(info["名单"])
        for member in info["名单"]:
            active = len(member["在任"])
            rows.append({
                "国家": country,
                "方位": info["方位"],
                "家族": member["名称"],
                "角色": member["角色"],
                "阶层": family_rank(member["角色"], active, sum(len(x["在任"]) for x in info["名单"])),
                "倾向": member["倾向"],
                "在任人数": active,
                "候补人数": len(member["候补"]),
            })
    return rows


def style_cell(cell, bold=False, size=10, color=INK, fill=None, align="center", wrap=True):
    cell.font = Font(name=ZH_FONT, bold=bold, size=size, color=color)
    if fill:
        cell.fill = PatternFill("solid", fgColor=fill)
    cell.alignment = Alignment(horizontal=align, vertical="center", wrap_text=wrap)
    cell.border = BORDER


def write_sheet(wb, title, columns, rows, widths=None):
    ws = wb.create_sheet(title)
    ws.freeze_panes = "A2"
    for idx, name in enumerate(columns, start=1):
        cell = ws.cell(1, idx, name)
        style_cell(cell, bold=True, size=10, color="FFFFFF", fill=TITLE_FILL)
        ws.column_dimensions[get_column_letter(idx)].width = (widths or {}).get(name, 12)
    for ridx, row in enumerate(rows, start=2):
        fill = ALT_FILL if ridx % 2 == 0 else None
        for cidx, name in enumerate(columns, start=1):
            cell = ws.cell(ridx, cidx, row.get(name, ""))
            style_cell(cell, fill=fill)
    return ws


def write_standard_roster(people, reserves, families, params):
    """写规范版 xlsx：五行表头 + 英文字段名。

    与 json 产物同源同值，但格式符合导表规范，
    这样 export --all 可以直接采纳，不必走 gen 流程。
    """
    from config_writer import Column, Sheet, write_workbook

    roster_cols = [
        Column("id", "编号", "string", "稳定 id，由国家+职位+节点编号哈希"),
        Column("name", "姓名", "string", "氏 + 名。先秦惯例男子称氏不称姓"),
        Column("surname", "姓", "string", "血缘标识，同姓不婚。不入名"),
        Column("shi", "氏", "string", "宗族标识，同一家族共用"),
        Column("gender", "性别", "string"),
        Column("age", "年龄", "int"),
        Column("country", "国家", "string"),
        Column("bloc", "方位", "string"),
        Column("position", "职位", "string"),
        Column("seat", "任职地", "string"),
        Column("parent_id", "上级编号", "string"),
        Column("family", "家族", "string", "平民为空，他们不属任何宗族"),
        Column("patron", "举荐", "string", "平民的举荐人（某家族家主）"),
        Column("family_tendency", "家族倾向", "string"),
        Column("origin", "出身", "string", "贵族 / 平民"),
        Column("persona", "人格", "string"),
        Column("strength", "力量", "int"),
        Column("agility", "敏捷", "int"),
        Column("intelligence", "智力", "int"),
        Column("charisma", "情商", "int"),
        Column("luck", "幸运", "int"),
        Column("loyalty", "忠诚", "int"),
        Column("ambition", "野心", "int"),
        Column("ability", "能力", "int"),
        Column("retinue", "部曲", "int"),
        Column("status", "状态", "string"),
    ]
    roster_rows = [[p.get(k.replace("_", ""), "") for k in ()] for p in []]  # 占位，下面重写
    # 用英文键取值，字段名与 Column.name 对应。
    roster_rows = []
    for p in people:
        e = to_english(p)
        roster_rows.append([e.get(c.name, "") for c in roster_cols])

    reserve_cols = [
        Column("id", "编号", "string"),
        Column("name", "姓名", "string", "氏 + 名。先秦惯例男子称氏不称姓"),
        Column("surname", "姓", "string", "血缘标识，同姓不婚。不入名"),
        Column("shi", "氏", "string", "宗族标识，同一家族共用"),
        Column("gender", "性别", "string"),
        Column("age", "年龄", "int"),
        Column("country", "国家", "string"),
        Column("bloc", "方位", "string"),
        Column("candidate_position", "候选职位", "string"),
        Column("family", "家族", "string", "平民为空，他们不属任何宗族"),
        Column("patron", "举荐", "string", "平民的举荐人（某家族家主）"),
        Column("family_tendency", "家族倾向", "string"),
        Column("persona", "人格", "string"),
        Column("status", "状态", "string"),
    ]
    reserve_rows = []
    for r in reserves:
        e = to_english_r(r)
        reserve_rows.append([e.get(c.name, "") for c in reserve_cols])

    family_cols = [
        Column("country", "国家", "string"),
        Column("bloc", "方位", "string"),
        Column("name", "家族", "string"),
        Column("role", "角色", "string", "皇族 / 外戚 / 军事 / 政治 / 财政 / 声望"),
        Column("rank", "阶层", "string", "公族 / 世卿 / 庶族"),
        Column("tendency", "倾向", "string"),
        Column("active_count", "在任人数", "int"),
        Column("reserve_count", "候补人数", "int"),
    ]
    family_rows = []
    for country, info in sorted(families.items()):
        for m in info["名单"]:
            active = len(m["在任"])
            family_rows.append([
                country, info["方位"], m["名称"], m["角色"],
                family_rank(m["角色"], active, sum(len(x["在任"]) for x in info["名单"])), m["倾向"],
                active, len(m["候补"]),
            ])

    target = OUT_XLSX.with_name("NPC名录_规范.xlsx")
    write_workbook(target, [
        Sheet("NobleRoster", roster_cols, roster_rows),
        Sheet("NobleReserve", reserve_cols, reserve_rows),
        Sheet("NobleFamily", family_cols, family_rows),
    ])
    print("规范版:", target)


# 中文字段 → 英文字段。运行时与导表工具都按英文键消费。
PERSON_FIELDS = {
    "编号": "id", "姓名": "name", "姓": "surname", "氏": "shi",
    "性别": "gender", "年龄": "age",
    "国家": "country", "方位": "bloc", "职位": "position", "任职地": "seat",
    "上级编号": "parent_id", "家族": "family", "举荐": "patron", "家族倾向": "family_tendency",
    "出身": "origin", "人格": "persona", "力量": "strength", "敏捷": "agility",
    "智力": "intelligence", "情商": "charisma", "幸运": "luck",
    "忠诚": "loyalty", "野心": "ambition", "能力": "ability",
    "部曲": "retinue", "状态": "status",
}


def to_english(person):
    """在任者转英文键。未知键原样保留，避免丢数据。"""
    out = {}
    for key, value in person.items():
        out[PERSON_FIELDS.get(key, key)] = value
    return out


def to_english_r(reserve):
    """候补转英文键。候补字段集不同，单独映射。"""
    mapping = {
        "编号": "id", "姓名": "name", "姓": "surname", "氏": "shi",
        "性别": "gender", "年龄": "age",
        "国家": "country", "方位": "bloc", "候选职位": "candidate_position",
        "家族": "family", "家族倾向": "family_tendency", "人格": "persona",
        "状态": "status",
    }
    return {mapping.get(k, k): v for k, v in reserve.items()}


def main():
    values, family_doc = load_inputs()
    values = attach_surname_map(values)
    positions = load_positions()
    params = {r["项"]: r["值"] for r in values["生成参数"]}
    rng = random.Random(params["随机种子"])
    random.seed(params["随机种子"])

    countries = sorted({p["国家"] for p in positions})
    families = build_families(countries, positions, values)
    bias = {r["方位"]: r["偏好"] for r in values["国家人格偏置"]}
    people = build_people(rng, positions, families, values, bias)
    reserves = build_reserves(rng, positions, families, people, values)
    households = build_households(families)

    # 名录：按职位层级、国家、地名排序，方便策划查阅。
    order = {name: i for i, name in enumerate(LEVEL_ORDER)}
    people.sort(key=lambda p: (order.get(p["职位"], 99), p["国家"], p["任职地"]))

    wb = Workbook()
    wb.remove(wb.active)
    notes = [
        {"段落": "本表由 工具/生成_npc.py 生成，不要手改。改 输入/数值库.json 后重跑。"},
        {"段落": "职位来源：十国行政区划.xlsx。君主 10、郡守 47、京县县长 13、郡县县长 94、要塞守将 24，合计 188。"},
        {"段落": "精英池 = 职位 × 1.6 ≈ 299 人，其中在任 188，候补 111。"},
        {"段落": "固定随机种子 {0}。改种子会重刷全部 NPC。".format(params["随机种子"])},
        {"段落": "姓名同国内不重名。家族名避让国名与地名。"},
    ]
    write_sheet(wb, "说明", ["段落"], notes, {"段落": 110})
    role_cols = ["编号", "姓名", "国家", "职位", "任职地", "家族", "出身", "人格",
                 "性别", "年龄", "力量", "敏捷", "智力", "情商", "幸运",
                 "忠诚", "野心", "能力", "部曲", "状态"]
    role_widths = {k: 10 for k in role_cols}
    role_widths.update({"姓名": 12, "国家": 14, "职位": 12, "任职地": 16, "家族": 12, "出身": 8})
    write_sheet(wb, "在任贵族", role_cols, people, role_widths)
    write_sheet(
        wb, "候补精英",
        ["编号", "姓名", "国家", "候选职位", "家族", "家族倾向", "人格", "性别", "年龄", "状态"],
        reserves,
        {"编号": 10, "姓名": 12, "国家": 14, "候选职位": 12, "家族": 12, "状态": 8},
    )
    write_sheet(
        wb, "家族总览",
        ["国家", "方位", "家族", "角色", "倾向", "在任人数", "候补人数"],
        households,
        {"国家": 14, "方位": 8, "家族": 12, "角色": 8, "倾向": 8},
    )
    wb.save(OUT_XLSX)

    # 额外写一份符合导表规范的 xlsx，供 export --all 采纳。
    write_standard_roster(people, reserves, families, params)

    # 输出统一英文键，供导表工具与运行时消费。
    OUT_JSON.write_text(
        json.dumps({
            "version": 1,
            "seed": params["随机种子"],
            "roster": [to_english(p) for p in people],
            "reserve": [to_english_r(r) for r in reserves],
            "family": [
                {"country": c, "bloc": f["方位"], "name": m["名称"],
                 "role": m["角色"],
                 "rank": family_rank(m["角色"], len(m["在任"]), sum(len(x["在任"]) for x in f["名单"])),
                 "tendency": m["倾向"],
                 "active_count": len(m["在任"]), "reserve_count": len(m["候补"])}
                for c, f in sorted(families.items()) for m in f["名单"]
            ],
        }, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("已写出", OUT_XLSX)
    print("已写出", OUT_JSON)
    print("在任 {0}，候补 {1}，家族 {2}".format(len(people), len(reserves), len(households)))
    by_kind = defaultdict(int)
    for person in people:
        by_kind[person["职位"]] += 1
    for kind in LEVEL_ORDER:
        if by_kind.get(kind):
            print("  {0} {1}".format(kind, by_kind[kind]))
    civilian = sum(1 for p in people if p["出身"] == "平民")
    print("平民出身 {0} 人（{1:.1%}）".format(civilian, civilian / len(people)))


if __name__ == "__main__":
    main()
