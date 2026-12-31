"""批次验收：按白名单读取权威输入，独立盘点规范表；禁止从历史目录推断数据。"""
import argparse
import csv
import hashlib
import json
import re
import runpy
import subprocess
import sys
import zipfile
from decimal import Decimal, localcontext
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
DOC = ROOT / "docs"
SETTING = DOC / "设定"
INPUTS = [
    SETTING / module / "输入" / (name + ".json") for module, name in (
        ("资源", "resources"), ("建筑", "buildings"), ("职业", "professions"),
        ("领地", "territory_hierarchy"), ("领地", "territory_status"),
        ("势力", "faction_status"), ("兵种", "units"), ("世界", "world_map"), ("贸易", "trade_market"),
    )
] + [DOC / "科技/输入/tech_tree.json", DOC / "一次性行动/输入/one_time_actions.json"]
POLICY = DOC / "政策/政策模块策划设计文档_v2.0.md"
RULES = [DOC / "战斗" / f"出征与战斗系统{kind}设计文档_v2.2.md" for kind in ("策划", "技术")]
CHECKS = [
    SETTING / module / "工具" / f"check_{key}.py" for module, key in (
        ("建筑", "economy_balance"), ("职业", "profession_system"), ("领地", "territory_hierarchy"),
        ("领地", "territory_status_sim"), ("势力", "faction_module"), ("兵种", "unit_system"),
        ("世界", "world_map"), ("贸易", "trade_system"),
    )
] + [DOC / "科技/工具/check_tech_tree.py", DOC / "一次性行动/工具/check_actions.py"]
SCHEMA = {"task_id", "generated_at", "seed", "sample_size", "source_snapshots", "assumptions",
          "red_flags", "sweeps", "candidate_options"}


def digest(path):
    with path.open("rb") as stream:
        result = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def rel(path):
    return path.relative_to(ROOT).as_posix()


def inventory():
    info = {}
    for path in INPUTS:
        obj = json.loads(path.read_bytes())
        counts = {key: len(rows) for key, rows in obj.items() if isinstance(rows, list)}
        if "territories" in obj:
            counts["traits"] = sum(len(x["traits"]) for x in obj["prefectures"] + obj["counties"])
        if "upkeeps" in obj:
            counts["unique_upkeep_resources"] = len({v["resource_id"] for v in obj["upkeeps"]})
        info[rel(path)] = dict(sha256=digest(path), version=obj.get("version"), counts=counts)
    pattern = r"^\| (?:\*\*[^|\n]+\*\* \| )?`([A-Z][A-Z_0-9]+)` \| [^|\n]+ \| [1-6] \|"
    ids = re.findall(pattern, POLICY.read_text(encoding="utf-8"), re.M)
    assert len(set(ids)) == len(ids), "政策明细中有重复 ID"
    info[rel(POLICY)] = dict(sha256=digest(POLICY), counts={"policies": len(ids)})
    for path in RULES:
        info[rel(path)] = dict(sha256=digest(path), version="v2.2")
    # 只读已采纳工作簿的内部目录；不启动导表器或把 Excel 当作第二份模型输入。
    adopted = ROOT / "tools/config/config/adopt.json"
    workbooks = {}
    for item in json.loads(adopted.read_bytes())["adopted"]:
        path = ROOT / item["source"]
        assert path.is_relative_to(SETTING) and "废弃" not in path.parts
        with zipfile.ZipFile(path) as workbook:
            sheets = ElementTree.fromstring(workbook.read("xl/workbook.xml")).findall(".//{*}sheet")
        selected = item["tables"] or [s.attrib["name"] for s in sheets if not s.attrib["name"].startswith("#")]
        assert set(selected) <= {s.attrib["name"] for s in sheets}
        workbooks[rel(path)] = {"tables": selected, "sha256": digest(path)}
    for path, x in info.items():
        print(x["sha256"], path, x.get("counts", ""), flush=True)
    return {"evidence": "[实测脚本]", "inputs": info, "adoption_sha256": digest(adopted),
            "workbooks": workbooks, "adopted_table_count": sum(len(w["tables"]) for w in workbooks.values())}


def baseline():
    results = {}
    for path in CHECKS:
        run = subprocess.run([sys.executable, "-B", str(path)], cwd=ROOT, capture_output=True, encoding="utf-8")
        if run.returncode:
            raise RuntimeError(f"{path.name}: {run.returncode}\n{run.stdout}\n{run.stderr}")
        results[rel(path)] = dict(exit_code=run.returncode, sha256=digest(path),
                                  last_line=run.stdout.strip().splitlines()[-1], evidence="[实测脚本]")
        print(f"PASS {path.name}")
    return results


def pollution_precision():
    """对旧自检同一初值、同一物理单位核查绝对误差，不以相对误差代替 1e-9。"""
    script = SETTING / "领地/工具/check_territory_status_sim.py"
    module = runpy.run_path(str(script))
    spec = json.loads((SETTING / "领地/输入/territory_status.json").read_bytes())
    params = module["param_map"](spec)
    step = module["step_pollution_exact"]
    # 采用现行校验器的 1000 秒场景；再加入该校验器的基础、后期、极限排放率。
    results = []
    with localcontext() as ctx:
        ctx.prec = 48
        k = Decimal(str(params["pollution_natural_decay_per_real_sec"]))
        cap = Decimal(str(params["pollution_stock_cap"]))
        for emission in (70, 952, 4758, 20000):
            eq = Decimal(emission) / k

            def reference(stock, seconds):
                return min(cap, max(Decimal(0), eq + (stock - eq) * (-k * seconds).exp()))

            double = 123456.
            precise = Decimal("123456")
            for _ in range(100):
                double = step(double, emission, 0, 10, params)
                precise = reference(precise, 10)
            error = abs(double - step(123456., emission, 0, 1000, params))
            reference_error = abs(precise - reference(Decimal("123456"), 1000))
            assert reference_error < Decimal("1e-9")
            results.append(dict(emission_per_s=emission, float64_abs_error=error, float64_pass=error < 1e-9,
                                decimal48_abs_error=str(reference_error), evidence="[实测脚本]"))
    return results


def prestige_gate():
    """隔离声望一项：允许跳过未完成的同代旁支，不把全清时代的实验日程误读成 DAG 硬锁。"""
    techs = json.loads((DOC / "科技/输入/tech_tree.json").read_bytes())["techs"]
    reachable = set()
    while True:
        unlocked = {r["id"] for r in techs if not r["cost"].get("prestige", 0)
                    and set(r.get("prereq_techs", [])) <= reachable}
        if unlocked == reachable:
            break
        reachable |= unlocked
    fees = {r["id"]: r["cost"]["prestige"] for r in techs if r["cost"].get("prestige", 0)}
    return dict(evidence="[模型推演]", condition="零声望；所有非声望资源、建筑、地域与其他条件可满足，不限时代全清",
                reachable=len(reachable), blocked=sorted({r["id"] for r in techs} - reachable),
                direct_fees=fees, total_prestige=sum(fees.values()))


def wind_stack():
    """可共同存在的满配电力样本：只取明确影响风电的文本条款，不把互斥政策当成免费加成。"""
    policy_specs = {
        "GOV_STATE_SOCIALISM": "电力建筑发电量", "ENV_CLEAN": "太阳能发电站发电量",
        "ENV_INDEPENDENCE": "清洁能源及核发电站发电量", "PREF_LY_2": "水电/风电/光电发电量",
    }
    tech_specs = {"TECH_PHY_UNIFIED_FIELD": "全领地实时发电总量额外", "TECH_IND_CLEAN_GRID": "清洁发电量"}
    text = POLICY.read_text(encoding="utf-8")
    techs = json.loads((DOC / "科技/输入/tech_tree.json").read_bytes())["techs"]
    effects = {}
    for key, prefix in (policy_specs | tech_specs).items():
        if key in policy_specs:
            line = re.search(rf"^\| (?:\*\*[^|\n]+\*\* \| )?`{key}` \|.*$", text, re.M).group()
        else:
            line = next(t["effect"] for t in techs if t["id"] == key)
        effects[key] = float(re.search(re.escape(prefix) + r"\+([\d.]+)%", line)[1]) / 100
    status = json.loads((SETTING / "领地/输入/territory_status.json").read_bytes())
    buildings = json.loads((SETTING / "建筑/输入/buildings.json").read_bytes())["buildings"]
    professions = json.loads((SETTING / "职业/输入/professions.json").read_bytes())["professions"]
    base = -next(b["power"] for b in buildings if b["id"] == "wind_power")
    eng = next(p for p in professions if p["id"] == "civ_engineer")
    values = []
    for n in (0, 100, 101):
        aura = min(eng["effect_cap"], n * eng["effect_value"])
        for w in status["season_weather_matrix"]:
            watts = base * (1 + sum(effects.values()) + aura) * w["wind_power_mult"]
            values.append(dict(engineers=n, weather_id=w["id"], weather_mult=w["wind_power_mult"],
                               gross_W=round(watts, 9)))
    return dict(evidence="[模型推演]", condition="雷阳府出生、公民→社会主义、环保清洁→能源自主；"
                "前置/成本均就绪，其他特色、工作效率与临时修正固定为1；仅测1座在运风电站",
                direct_additive=effects, base_W=base, cases=values)


def task_manifest(number):
    name = f"TASK-{number:02}"
    folder = HERE / name
    metric = json.loads((folder / "metrics.json").read_bytes())
    assert SCHEMA <= metric.keys() and metric["task_id"] == name and metric["seed"] == 20261231, name
    assert all(metric[key] for key in ("source_snapshots", "assumptions", "red_flags", "sweeps"))
    assert len(metric["candidate_options"]) >= 3
    tables = {}
    for path in sorted((folder / "tables").glob("*.csv")):
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream)
            header = next(reader)
            count = 0
            for row in reader:
                assert len(row) == len(header), f"{path}:{reader.line_num}"
                count += 1
        assert count > 0, path
        tables[path.name] = {"rows": count, "sha256": digest(path)}
    assert tables and (folder / "reproduce.sh").is_file()
    return {"summary": f"{name}/summary.md", "summary_sha256": digest(folder / "summary.md"),
            "metrics": f"{name}/metrics.json", "metrics_sha256": digest(folder / "metrics.json"),
            "options": len(metric["candidate_options"]), "sample_size": metric["sample_size"],
            "tables": tables, "evidence": "[实测脚本]"}


def verify_links():
    """验收主回复与交付索引的相对链接；即使复制整个仓库，证据入口仍应可打开。"""
    report = DOC / "分析/EverRealm 基础数据统计、曲线拟合与数值模拟任务-gpt6.2astra.md"
    for path in (report, HERE / "README.md"):
        for link in re.findall(r"\[[^\]\n]*\]\(([^)\n]+)\)", path.read_text(encoding="utf-8")):
            target = unquote(link.split("#", 1)[0])
            if target and "://" not in target:
                assert (path.parent / target).is_file(), f"{path.name}: 无效链接 {link}"


def performance_reference():
    # 报告中的本机耗时是一次实际观测：留存该次表格，使后续复测不覆盖论文式引数。
    root = HERE / "TASK-08"
    metric = json.loads((root / "metrics.json").read_bytes())
    def rows(name):
        with (root / "tables" / name).open(encoding="utf-8", newline="") as stream:
            return list(csv.DictReader(stream))
    return {"evidence": "[实测脚本]", "generated_at": metric["generated_at"], "host": metric["host"],
            "seed": metric["seed"], "offline": rows("offline.csv"), "single_day_stats": rows("single_day_stats.csv"),
            "fingerprints": rows("fingerprints.csv"), "inputs": metric["source_snapshots"]["files"]}


def publish(obj, name):
    # 写完再替换；中断不会截断已发布清单。
    path = HERE / name
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("sources", "publish", "verify", "record-timing"))
    args = parser.parse_args()
    if args.stage == "record-timing":
        publish(performance_reference(), "report-timing.json")
        return
    snapshot = inventory()
    snapshot["pollution_t02"] = pollution_precision()
    snapshot["prestige_only_dependency_check"] = prestige_gate()
    snapshot["compatible_wind_stack"] = wind_stack()
    if args.stage == "sources":
        snapshot["validators"] = baseline()
        publish(snapshot, "sources.json")
        return
    saved = json.loads((HERE / "sources.json").read_bytes())
    assert snapshot == {k: v for k, v in saved.items() if k != "validators"}, "输入快照已变化，请复跑"
    manifest = {f"TASK-{n:02}": task_manifest(n) for n in range(1, 9)}
    if args.stage == "publish":
        publish(manifest, "manifest.json")
    else:
        assert manifest == json.loads((HERE / "manifest.json").read_bytes()), "交付物与批次清单不一致"
        reference = json.loads((HERE / "report-timing.json").read_bytes())
        current = performance_reference()
        assert current["inputs"] == reference["inputs"] and current["fingerprints"] == reference["fingerprints"], \
            "性能可以波动，同一批次同一种子的十二个终态不能漂移"
        verify_links()
    print(f"通过：8 个标准数据包，{sum(len(t['tables']) for t in manifest.values())} 张明细 CSV")


if __name__ == "__main__":
    main()
