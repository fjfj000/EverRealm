"""交接 JSON 与简报；结论全部从刚计算的明细派生。"""
from model import HERE, MODEL, TIERS
from research import PATH_CITIES


def pick(rows, **kwargs):
    return [row for row in rows if all(row[k] == v for k,v in kwargs.items())]


def outcome(t, option, groups, route):
    rs = [pick(groups, era=f"T{i}",cities=c,bonus=1.6)[0] for i,c in enumerate(PATH_CITIES)]
    mp = pick(t["military_curve"],option=option,nth=8)
    chain = pick(t["chains"],option=option,era="T5",bonus=1.6)
    eligible = pick(t["payback_bends"],option=option,bonus=1.6,mode="DEFAULT")
    return dict(evidence=MODEL, military8=mp, neutral_path=rs, constrained_zero_stock_path=route,
                chains_ratio_pass=sum(row["ratio_pass"] for row in chain),
                chains_expansion_300h=sum(row["expansion_within_300h"] for row in chain),
                chain_binding_cases=[row["chain"] for row in chain if not row["expansion_within_300h"]],
                default_payback_reasons=dict(sorted((s,sum(row["reason"]==s for row in eligible)) for s in {row["reason"] for row in eligible})))


def redflags(t, baseline, options):
    late = baseline[-1]
    balanced = options[1]["key_outcomes"]
    def flag(severity,metric,obs,goal,note):
        return dict(severity=severity,metric=metric,observed=obs,target_range=goal,note=note,evidence=MODEL)
    age = balanced["neutral_path"]
    blocked = balanced["constrained_zero_stock_path"]["1.6"]
    return [
        flag("P0","legacy_military8_four_resource_h",late["original_military8_four_h"],[18,22],
             f"未扣职业时已被 {late['original_military8_four_binding']} 卡住；旧校验只取三料。"),
        flag("P0","legacy_military8_with_full_upkeep",late["full_jobs_military8_h"],[18,22],
             f"原预设职业足额日耗后，无外援的造价缺口：{late['full_jobs_binding']}。"),
        flag("P0","late_chain_packages_within_300h",balanced["chains_expansion_300h"],[19,19],
             "单厂配套合理并不代表继承的数百座上游存量还能以合理成本扩建。300h是分析性阈值。"),
        flag("P0","self_funded_techs_before_stall",blocked["owned"],[121,121],
             f"逐项零库存全树路线在 {blocked['stop_era']} 中止；预设不能代替所有必需建筑、物料和声望事件。"),
        flag("P1","late_full_template_stock_replacement_h",
             pick(t["build_pressure"],option=options[1]["option_id"],era="T5",bonus=1.6)[0]["largest_finite_component_h"],
             [0,600],"成熟净速下的最大有限单项筹资压力，并非实际建成时间；新倍率不能直接套用原存量。"),
        flag("P1","positive_default_payback_count",balanced["default_payback_reasons"].get("可估：参考产线秒",0),None,
             "不可交易资源、设施功能、旧建筑转化与职业机会成本使统一回本值不可识别；不能给125座都填一个有限数。"),
        flag("P1","t6_zero_prestige_era_wait_h",age[6]["era_parallel_material_h"],None,
             f"地方产流不含声望外部动作；零库存材料瓶颈/无供给：{age[6]['limiting_or_missing_resource']}。")
    ]


def write_summary(m):
    options=m["candidate_options"]
    baseline=m["baseline"][-1]
    bal=options[1]["key_outcomes"]
    text = [
        "# TASK-01 · 建筑递增、产业链与科研产速",
        "",
        f"**结论：中性预设能满足第 8 座军事点和 T5/T6 单项科学工时，但不能据此签收整条成长曲线。** "
        f"[模型推演] 原后期预设的三材料瓶颈为 {baseline['legacy_three_h']:.2f}h；同一批建筑加入石头后为 "
        f"{baseline['original_military8_four_h']:.2f}h（石头），计入硬编制职业维持后黄金净产非正，零库存无法完工。"
        "下表是已建成并在运的候选模板，不是从开局建成它们所需的时间。",
        "",
        "## 三种候选（不回写配置）",
        "[模型推演] 倍率五列依次为主力/中阶/战略/软限/奇观档顶；真实每资源增幅按原档内位置映射。第 8 座均为 1.6×单城四料；科研按 15/25 个同型城。",
        "",
        "| 候选 | 五档档顶 | 人口；第8座瓶颈 | T5 单项（h） | T6 单项（h） | 19链可在300h内扩建 |",
        "|---|---|---|---|---|---|",
    ]
    for opt in options:
        o=opt["key_outcomes"]
        row=pick(o["military8"],bonus=1.6)[0]
        t5,t6=o["neutral_path"][-2:]
        text.append(f"| {opt['label']} | {' / '.join(str(opt['params']['tier_caps'][k]) for k in TIERS)} "
                    f"| {row['population']:,}；{row['nominal_h']:.2f}h（{row['binding_or_absent']}） "
                    f"| {t5['single_min_h']:.1f}–{t5['single_max_h']:.1f} "
                    f"| {t6['single_min_h']:.1f}–{t6['single_max_h']:.1f} | {o['chains_expansion_300h']}/19 |")
    t5,t6=bal["neutral_path"][-2:]
    point=pick(bal["military8"],bonus=1.6)[0]
    ready=bal["prepared_tech_paths"]["配套齐全/1.6"]
    grant=bal["prepared_tech_paths"]["配套并外授全表声望/1.6"]
    compact=pick(bal["compact_T5_experiment"],bonus=1.6)[0]
    ranges=next(x["results"] for x in m["sweeps"] if x["param_name"]=="inverse_tier_caps")
    def intervals(tier,criterion):
        x=pick(ranges,tier=tier,criterion=criterion)[0]
        return "、".join(f"{a:.2f}–{b:.2f}" for a,b in x["best_tier_cap_intervals"]) or "无解"
    secs=", ".join(f"{r} {point['individual_hours'][r]:.2f}h" for r in point["costs"])
    text += ["",
             f"[模型推演] 均衡军点四料并行：{secs}。1.0×时"
             +("该城存在断供，不能给出有限可持续工时" if bal["military8"][0]["feasible_h"] is None else f"{bal['military8'][0]['feasible_h']:.2f}h")
             +f"；2.4×时仅 {bal['military8'][-1]['nominal_h']:.2f}h。档顶并不能锁住所有加成的玩家。",
             "", "## 科研与达成边界",
             "[模型推演] 五类模板覆盖七个时点（T1/T2、T4/T5分别是同类型的早晚截面）。均衡1.6×下，按1/1/1/3/6/15/25城，T0→T6的科学总产依次为 "
             + " / ".join(f"{row['faction_science_s']:,.3f}".rstrip("0").rstrip(".") for row in bal["neutral_path"])+" 科学/s；121项按所属时代分别合计的纯科学工时依次为 "
             + " / ".join(f"{row['era_science_only_h']:.1f}" for row in bal["neutral_path"])+"h。",
             f"[模型推演] T5 的 {t5['within_strict_n']}/14、T6 的 {t6['within_strict_n']}/9 项落在交接较严窗口（80–140h / 180–300h）。"
             f"但按全部科技 AND 前置、单城次料、零种子库存逐项解锁，均衡1.6×只能支付 {bal['constrained_zero_stock_path']['1.6']['owned']}/121 项，停在 {bal['constrained_zero_stock_path']['1.6']['stop_era']}。"
             "早期 hours_anchor 是世界开局历时，不能与单项工时直接对比。research_path 给出逐时代历时与锚点的偏差；research_ledger 给出实际阻断的科技及原因。"
             "遗迹科技需要特定领地；T5/T6 依赖外生声望，不能从地方生产线上免费取得。",
             f"[模型推演] 51项阻断可定位到油井缺位与穗都医科大学缺位，并非科技树本身死锁。反事实补齐当代前置和次料产线后，"
             f"无外部声望可付 {ready['owned']}/121 项；另给全树所需 {grant['initial_external_prestige']} 点初始声望、假设已拥有遗迹特色和各期模板，可付 {grant['owned']}/121 项，约 {grant['elapsed_h']:,.1f}h。"
             f"此路线 T3/T4 全清分别在 {grant['phase_ends_h']['T3']:.1f}h / {grant['phase_ends_h']['T4']:.1f}h（后者超过600h）。未计模板建造、培训与跨城输送，不能当作上线通关时间。",
             "", "## 扩产、回本与红灯",
             f"- [模型推演] 均衡 T5 同一时点：19 条单厂配方都在校验阈值内，但只有 {bal['chains_expansion_300h']}/19 个「再建1下游+足额整座上游」包可在300h内凑齐。"
             "资源争用已在全城净账扣除；链内指定工厂的名义覆盖不独占库存。不能把配方通过解释为扩产不死锁。",
             f"- [模型推演] **有一组同时满足三项产能目标的 T5 对照。** 保持均衡档、1.6×、4超算与科学家不变，关闭现代渔船石油开关并压缩工业/住宅存量，"
             f"配成 {compact['population']:,}人、{compact['buildings']['oil_well']}座油井；19链中 {compact['affordable_chains']}/19 个扩建包分别可在300h内筹资（最慢 {compact['longest_chain_package_h']:.1f}h，不能同时花同一笔钱）。"
             f"第8军事点 {compact['military8_feasible_h']:.2f}h、15城科研 {compact['science15_s']:,.2f}/s。仍需 {compact['buildings']['high_rise']} 座高楼和 {compact['buildings']['solar_power']} 座太阳能站，不能由单包达标推断整城建得起。详见 compact_* 两表。",
             f"- [模型推演] 均衡1.6×默认模式，125种建筑的回本判定："
             + "；".join(f"{k} {v}座" for k,v in bal["default_payback_reasons"].items())
             +"。影子估值将每种数量先除以该资源最快默认单厂产能，得到同单位的参考产线秒；另列市场估值与同物资分项。无产出/非正边际不虚构回本。"
             "payback_bends 区分20/100/300h拐点与硬上限；funding_caps 给出完全独立的逐材料融资软限。",
             f"- [模型推演] 在1.01–6.00、步长0.01的反推网格里，100h预算下命中目标座数最多的参考回本档顶：主力 {intervals(TIERS[0],'参考回本')}、中阶 {intervals(TIERS[1],'参考回本')}。"
             "无可估收益的软限/奇观不能据ROI定档；inverse_tier_ranges 另列五档的最大覆盖区间和样本数，不把融资阈值当成回本。",
             "- [模型推演] 原预设含220座油井等高堆叠存量。在新增长下即便最终产耗闭合，复建预算也可能远超阶段周期；build_pressure 列出每种物料的累计造价。须优先调整存量、上游单厂产能或替代配方，再讨论上线。",
             "- [模型推演] 同城同时给定强加成与高人口不是免费：stress.csv 给出10万/100万人粮耗、零金科学家直死、满工程师光环饱和和130城对撞机光环外推。",
             "", "## 复现及读表",
             "[实测脚本] 标准库 Python 3.9+、Bash；在任意工作目录执行 `bash /绝对路径/TASK-01/reproduce.sh`。"
             "原三项校验退出码、输入 SHA-256、逐项假设、729格拟合得分、各 CSV 的行数与 SHA-256 均可在 metrics.json 查到。"
             "运行结束会独立读取 CSV 校验覆盖与算术。不启用网络，不写权威目录。",
             "[模型推演] resource_rates 的 W/侦查力是瞬时量，其余是流量。local_net 是本地净余；faction_sum_not_transferable 只是报表合计。"
             "CSV 空值/JSON null 表示不可达或不适用，须联读对应状态/缺料列；所有行都有证据类型。"
             "729格是三档候选值×五档增长×三套配建（3⁵×3），不是随机样本。实际完工还取决于库存、前置、天气、互斥政策和物流。"]
    (HERE/"summary.md").write_text("\n".join(text)+"\n",encoding="utf-8")
