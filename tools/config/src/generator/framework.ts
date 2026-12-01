/**
 * 生成器框架。
 *
 * 生成器（如 NPC）按规则算出数据，但策划可能想手改几条。
 * 两边都改会打架，所以把「生成」与「覆盖」分开：
 *
 *   config/XxxGen.xlsx           生成参数（种子、数量）
 *   config/XxxRoster_Override.xlsx  人工覆盖（只写想改的字段）
 *              ↓ 跑生成器
 *   tools/config/generated/XxxRoster.json   生成结果（随时可被重跑覆盖）
 *              ↓ 应用覆盖
 *   assets/resources/config/XxxRoster.json  最终产物
 *
 * 三种模式：
 *   generate  只生成，不读覆盖，不写运行时
 *   merge     生成 + 覆盖 + 写运行时（默认）
 *   diff      生成 + 覆盖，只报告与现有产物的差异
 */
import { readFile, writeFile, mkdir } from "node:fs/promises";
import { existsSync } from "node:fs";
import { basename, dirname, join, relative } from "node:path";

import type { Issue } from "../schema/types.js";

export type GeneratorMode = "generate" | "merge" | "diff";

/** 覆盖表的一行：id + 要改的字段。 */
export interface OverrideRow {
    id: string;
    [field: string]: unknown;
}

/** 覆盖应用结果。 */
export interface MergeResult {
    /** 合并后的完整数据。 */
    merged: unknown[];
    /** 生效的覆盖条数。 */
    applied: number;
    /** 覆盖了不存在的 id。 */
    missing: string[];
    /** 覆盖了不存在的字段。 */
    badFields: string[];
    issues: Issue[];
}

/** 生成器需要一个稳定的主键。这里按约定取 `id`。 */
const KEY_FIELD = "id";

/**
 * 应用覆盖。
 *
 * 规则：
 *   - 覆盖行的 id 必须存在于生成结果，否则记进 missing 并报错
 *   - 只覆盖非空字段，空单元格保留生成值
 *   - 未知字段记进 badFields 并报警告
 */
export function applyOverrides(
    generated: Array<Record<string, unknown>>,
    overrides: OverrideRow[],
    tableName: string,
): MergeResult {
    const indices = new Map<string, number>();
    for (let i = 0; i < generated.length; i += 1) {
        const key = generated[i]?.[KEY_FIELD];
        if (key !== undefined && key !== null) indices.set(String(key), i);
    }

    const validFields = new Set(Object.keys(generated[0] ?? {}));
    const merged = generated.map((row) => ({ ...row }));
    const missing: string[] = [];
    const badFields: string[] = [];
    const issues: Issue[] = [];
    let applied = 0;

    for (const override of overrides) {
        const id = String(override[KEY_FIELD] ?? "").trim();
        if (!id) continue;
        const index = indices.get(id);
        if (index === undefined) {
            missing.push(id);
            issues.push({
                level: "error",
                table: tableName,
                field: KEY_FIELD,
                message: `覆盖了不存在的 ${KEY_FIELD}：${id}`,
            });
            continue;
        }
        const target = merged[index];
        if (!target) continue;
        let touched = false;
        for (const [field, value] of Object.entries(override)) {
            if (field === KEY_FIELD) continue;
            if (isEmptyValue(value)) continue;
            if (!validFields.has(field)) {
                if (!badFields.includes(field)) badFields.push(field);
                issues.push({
                    level: "warning",
                    table: tableName,
                    field,
                    message: `覆盖了不存在的字段：${field}`,
                });
                continue;
            }
            target[field] = value;
            touched = true;
        }
        if (touched) applied += 1;
    }

    return { merged, applied, missing, badFields, issues };
}

function isEmptyValue(value: unknown): boolean {
    if (value === null || value === undefined) return true;
    if (typeof value === "string") return value.trim() === "";
    return false;
}

/** 两条记录的差异。 */
export interface RowDiff {
    id: string;
    kind: "added" | "removed" | "changed";
    fields: Array<{ field: string; before: unknown; after: unknown }>;
}

/** 比对两份数据，按 id 对齐。 */
export function diffRows(
    before: Array<Record<string, unknown>>,
    after: Array<Record<string, unknown>>,
): RowDiff[] {
    const beforeMap = new Map<string, Record<string, unknown>>();
    for (const row of before) {
        const key = row[KEY_FIELD];
        if (key !== undefined) beforeMap.set(String(key), row);
    }
    const afterMap = new Map<string, Record<string, unknown>>();
    for (const row of after) {
        const key = row[KEY_FIELD];
        if (key !== undefined) afterMap.set(String(key), row);
    }

    const diffs: RowDiff[] = [];
    for (const [id, afterRow] of afterMap) {
        const beforeRow = beforeMap.get(id);
        if (!beforeRow) {
            diffs.push({ id, kind: "added", fields: [] });
            continue;
        }
        const changed: Array<{ field: string; before: unknown; after: unknown }> = [];
        const fields = new Set([...Object.keys(beforeRow), ...Object.keys(afterRow)]);
        for (const field of fields) {
            const a = beforeRow[field];
            const b = afterRow[field];
            if (JSON.stringify(a) !== JSON.stringify(b)) {
                changed.push({ field, before: a, after: b });
            }
        }
        if (changed.length) diffs.push({ id, kind: "changed", fields: changed });
    }
    for (const id of beforeMap.keys()) {
        if (!afterMap.has(id)) diffs.push({ id, kind: "removed", fields: [] });
    }
    return diffs;
}

export interface RunOptions {
    /** 生成器名，用于报告。 */
    name: string;
    /** 模式。 */
    mode: GeneratorMode;
    /** 生成结果数组。 */
    generated: Array<Record<string, unknown>>;
    /** 覆盖行。空数组表示无覆盖。 */
    overrides: OverrideRow[];
    /** 生成结果 JSON 的路径。 */
    generatedPath: string;
    /** 运行时 JSON 的路径。 */
    runtimePath: string;
    /** 写盘。 */
    write?: boolean;
}

export interface RunSummary {
    mode: GeneratorMode;
    total: number;
    applied: number;
    missing: string[];
    badFields: string[];
    diffs: RowDiff[];
    issues: Issue[];
    written: string[];
}

/** 跑一次生成流水线。 */
export async function runGenerator(options: RunOptions): Promise<RunSummary> {
    const { name, mode, generated, overrides, generatedPath, runtimePath } = options;
    const write = options.write !== false;

    // merge 与 diff 都应用覆盖；generate 只用生成结果。
    const merged =
        mode === "generate"
            ? { merged: generated.map((r) => ({ ...r })), applied: 0, missing: [], badFields: [], issues: [] }
            : applyOverrides(generated, overrides, name);

    const issues: Issue[] = [...merged.issues];
    const written: string[] = [];

    if (mode !== "diff" && write) {
        await writeJsonArray(generatedPath, generated, name);
        written.push(generatedPath);
    }

    // 与现有运行时产物比对，让调用方知道这次改了什么。
    let diffs: RowDiff[] = [];
    if (existsSync(runtimePath)) {
        try {
            const text = await readFile(runtimePath, "utf8");
            const existing = JSON.parse(text) as unknown;
            let before: Array<Record<string, unknown>> = [];
            if (Array.isArray(existing)) {
                before = existing as Array<Record<string, unknown>>;
            } else if (existing && typeof existing === "object") {
                const obj = existing as Record<string, unknown>;
                // 兼容三种形态：{rows:[...]}、{<name>:[...]}、单对象。
                if (Array.isArray(obj[name])) {
                    before = obj[name] as Array<Record<string, unknown>>;
                } else if (Array.isArray(obj["rows"])) {
                    // 旧格式兼容。
                    before = obj["rows"] as Array<Record<string, unknown>>;
                } else if (false) {
                    before = obj[name] as Array<Record<string, unknown>>;
                }
            }
            if (before.length > 0) {
                diffs = diffRows(before, merged.merged as Array<Record<string, unknown>>);
            } else {
                diffs = merged.merged.map((row) => ({
                    id: String((row as Record<string, unknown>)[KEY_FIELD] ?? ""),
                    kind: "added" as const,
                    fields: [],
                }));
            }
        } catch {
            // 现有产物损坏时不算错误，当成全新生成。
        }
    } else if (mode !== "generate") {
        diffs = merged.merged.map((row) => ({
            id: String((row as Record<string, unknown>)[KEY_FIELD] ?? ""),
            kind: "added" as const,
            fields: [],
        }));
    }

    if (mode === "merge" && write) {
        await writeJsonArray(runtimePath, merged.merged, name);
        written.push(runtimePath);
    }

    return {
        mode,
        total: merged.merged.length,
        applied: merged.applied,
        missing: merged.missing,
        badFields: merged.badFields,
        diffs,
        issues,
        written,
    };
}

/**
 * 写 JSON 数组。
 *
 * 键名用表名（与 export 产物的 {version, 表名: [...]} 一致），
 * 不用通用的 `rows`。两边格式一致才不会互相覆盖成不同形状。
 */
async function writeJsonArray(path: string, rows: unknown[], tableName?: string): Promise<void> {
    await mkdir(dirname(path), { recursive: true });
    const key = tableName ?? basename(path).replace(/\.json$/i, "");
    const text = JSON.stringify({ version: 1, [key]: rows }, null, 2) + "\n";
    await writeFile(path, text, "utf8");
}

/** 把覆盖表读成行数组。覆盖表就是普通的 list 表。 */
export function toOverrides(rows: Array<Record<string, unknown>>): OverrideRow[] {
    return rows.map((row) => {
        const out: OverrideRow = { id: String(row[KEY_FIELD] ?? "") };
        for (const [key, value] of Object.entries(row)) {
            if (key === KEY_FIELD) continue;
            out[key] = value;
        }
        return out;
    });
}

/** 生成差异摘要，供 CLI 打印。 */
export function summarizeDiffs(diffs: RowDiff[]): {
    added: number;
    removed: number;
    changed: number;
    sample: string[];
} {
    const added = diffs.filter((d) => d.kind === "added").length;
    const removed = diffs.filter((d) => d.kind === "removed").length;
    const changed = diffs.filter((d) => d.kind === "changed").length;
    const sample = diffs.slice(0, 6).map((d) => {
        if (d.kind === "changed") {
            const first = d.fields[0];
            const brief = first ? `${first.field}: ${formatValue(first.before)} → ${formatValue(first.after)}` : "";
            return `${d.id} 改 ${d.fields.length} 个字段（${brief}）`;
        }
        return `${d.id} ${d.kind === "added" ? "新增" : "删除"}`;
    });
    return { added, removed, changed, sample };
}

function formatValue(value: unknown): string {
    if (value === undefined || value === null) return "空";
    const text = String(value);
    return text.length > 20 ? `${text.slice(0, 20)}…` : text;
}

/**
 * 目录辅助：由项目根推生成器相关路径。
 *
 * 运行时路径要跟 export 的产物对齐：产物按模块分目录（config/npc/NobleRoster.json），
 * 所以这里必须接收 module 参数，否则会写到根目录、和 export 的产物共存两份。
 */
export function generatorPaths(
    root: string,
    name: string,
    module = "",
): {
    generated: string;
    runtime: string;
    override: string;
} {
    const runtimeBase = module
        ? join(root, "assets/resources/config", module)
        : join(root, "assets/resources/config");
    return {
        generated: join(root, "tools/config/generated", `${name}.json`),
        runtime: join(runtimeBase, `${name}.json`),
        override: join(root, "config", `${name}_Override.xlsx`),
    };
}

/** 报告用：相对项目根的路径。 */
export function relativeTo(root: string, path: string): string {
    return relative(root, path);
}
