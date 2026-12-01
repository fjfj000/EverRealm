# -*- coding: utf-8 -*-
"""把「前置」字段拆成 require_id（真引用）与 require_note（条件说明）。

分类规则：
  1. 值本身是合法 id          → require_id = 值
  2. 值由若干 id / 名称组成    → 逐个解析成 id，用竖线连接；解析不出的进 require_note
  3. 值是名称                 → 换成对应 id
  4. 其他（纯条件描述）        → require_note = 值

名称到 id 的对照来自同表的「名称」列与官署表。
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "docs/country/建筑/输入/建筑.json"


def load():
    return json.loads(SOURCE.read_text(encoding="utf-8"))


def build_lookup(doc):
    """名称 → id。建筑与官署都算。"""
    lookup = {}
    for item in doc["建筑"]:
        lookup[item["名称"]] = item["编号"]
    for item in doc["官署"]:
        lookup[item["名称"]] = item["编号"]
    return lookup


def split_tokens(raw):
    """把「EC2、户部」「EC3 或 EC4」拆成词。"""
    for sep in ("、", "或", "，", ",", "|"):
        raw = raw.replace(sep, " ")
    return [t.strip() for t in raw.split() if t.strip()]


def normalize(raw, ids, lookup):
    """返回 (require_id, require_note)。"""
    text = (raw or "").strip()
    if not text:
        return "", ""

    # 直接是合法 id
    if text in ids:
        return text, ""

    tokens = split_tokens(text)
    resolved = []
    unresolved = []
    for token in tokens:
        if token in ids:
            resolved.append(token)
        elif token in lookup:
            resolved.append(lookup[token])
        else:
            unresolved.append(token)

    if resolved:
        # 解析出的 id 用竖线连接；解析不出的词进备注。
        return "|".join(resolved), " ".join(unresolved)
    # 全部解析不出，视为条件说明。
    return "", text


def main():
    doc = load()
    lookup = build_lookup(doc)
    ids = set(lookup.values())

    for table, key in (("建筑", "建筑"), ("官署", "官署")):
        changed = 0
        for row in doc[key]:
            raw = row.get("前置", "")
            rid, note = normalize(raw, ids, lookup)
            if rid != raw:
                row["前置"] = rid
                changed += 1
            if note:
                row["前置说明"] = note
        print(f"{table}: {changed} 行被规范化")

    # 写回前先备份原始文件。
    backup = SOURCE.with_suffix(".json.bak")
    backup.write_text(SOURCE.read_text(encoding="utf-8"), encoding="utf-8")
    SOURCE.write_text(
        json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"已写回 {SOURCE}")
    print(f"备份 {backup}")

    # 统计结果
    empty = sum(1 for b in doc["建筑"] if not b.get("前置"))
    noted = sum(1 for b in doc["建筑"] if b.get("前置说明"))
    print(f"建筑表：前置为空 {empty}，带前置说明 {noted}")


if __name__ == "__main__":
    main()
