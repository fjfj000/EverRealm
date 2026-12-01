/**
 * 校验器。
 *
 * 分两层：
 *   1. 单字段校验：类型、范围、集合、正则、长度、必填
 *   2. 跨表校验：引用完整性、唯一性
 *
 * 只产 Issue，不改数据。上层决定哪些级别阻塞导出。
 */
import type { Field, Issue, Table, TableSet, Validator } from "../schema/types.js";

/** 表头占用五行，数据从第 5 行开始。报告里的行号按 Excel 实际行计。 */
const DATA_ROW_OFFSET = 4;

/** 校验选项。 */
export interface ValidateOptions {
    /** 哪些级别算阻塞。默认只有 error。 */
    blockingLevels?: Array<Issue["level"]>;
}

/** 校验结果。 */
export interface ValidateResult {
    issues: Issue[];
    /** 是否有阻塞级问题。 */
    blocked: boolean;
    /** 统计：每张表各几条问题。 */
    summary: Array<{ table: string; errors: number; warnings: number }>;
}

/**
 * 校验整个 TableSet。
 *
 * 顺序很重要：先建表索引，再做引用校验，否则被引用的表还没索引。
 */
export function validate(
    tableSet: TableSet,
    options: ValidateOptions = {},
): ValidateResult {
    const blocking = new Set<Issue["level"]>(options.blockingLevels ?? ["error"]);
    const issues: Issue[] = [];

    // 第一遍：单字段校验。
    for (const table of tableSet.tables) {
        validateFields(table, issues);
    }

    // 第二遍：跨表引用。先建立「表名 → 主键集合」。
    const indices = buildKeyIndices(tableSet);
    for (const table of tableSet.tables) {
        validateReferences(table, indices, issues);
        validateUnique(table, issues);
    }

    const summary = summarize(tableSet, issues);
    return {
        issues,
        blocked: issues.some((i) => blocking.has(i.level)),
        summary,
    };
}

/** 建立每张表的主键集合，供引用校验使用。 */
export function buildKeyIndices(tableSet: TableSet): Map<string, Set<string>> {
    const indices = new Map<string, Set<string>>();
    for (const table of tableSet.tables) {
        const keys = new Set<string>();
        const keyField = table.keyField ?? "id";
        for (const row of table.rows) {
            const value = row[keyField];
            if (value !== undefined && value !== null && value !== "") {
                keys.add(String(value));
            }
        }
        indices.set(table.name, keys);
        // 兼容用中文 sheet 名引用。
        indices.set(table.sheet, keys);
    }
    return indices;
}

/** 单字段校验：范围、集合、正则、长度、必填。 */
function validateFields(table: Table, issues: Issue[]): void {
    for (const field of table.fields) {
        if (!field.exported) continue;
        const rules = field.validators;
        if (rules.length === 0) continue;

        for (let i = 0; i < table.rows.length; i += 1) {
            const row = table.rows[i];
            if (!row) continue;
            const value = getPath(row, field.name);
            const rowNo = i + 1;

            for (const rule of rules) {
                const issue = checkRule(table, field, value, rule, rowNo);
                if (issue) issues.push(issue);
            }
        }
    }
}

/** 单条规则检查。通过返回 null。 */
function checkRule(
    table: Table,
    field: Field,
    value: unknown,
    rule: Validator,
    rowNo: number,
): Issue | null {
    const empty = value === undefined || value === null || value === "";

    switch (rule.kind) {
        case "required":
            if (empty) {
                return makeIssue("error", table, rowNo, field.name, "必填字段为空");
            }
            return null;

        case "range": {
            if (empty) return null;
            const [lowText, highText] = (rule.arg ?? "").split("-");
            const low = Number(lowText);
            const high = Number(highText);
            const n = Number(value);
            if (!Number.isFinite(n)) {
                return makeIssue("warning", table, rowNo, field.name, `不是数值，无法做范围检查：${String(value)}`);
            }
            if (Number.isFinite(low) && n < low) {
                return makeIssue("warning", table, rowNo, field.name, `${n} 小于下限 ${low}`);
            }
            if (Number.isFinite(high) && n > high) {
                return makeIssue("warning", table, rowNo, field.name, `${n} 大于上限 ${high}`);
            }
            return null;
        }

        case "set": {
            if (empty) return null;
            const allowed = (rule.arg ?? "").split(",").map((s) => s.trim()).filter(Boolean);
            if (allowed.length === 0) return null;
            if (!allowed.includes(String(value))) {
                return makeIssue(
                    "warning",
                    table,
                    rowNo,
                    field.name,
                    `不在允许集合内：${String(value)}（允许 ${allowed.join("/")}）`,
                );
            }
            return null;
        }

        case "regex": {
            if (empty || !rule.arg) return null;
            try {
                const pattern = new RegExp(rule.arg);
                if (!pattern.test(String(value))) {
                    return makeIssue("warning", table, rowNo, field.name, `不符合正则 ${rule.arg}：${String(value)}`);
                }
            } catch {
                return makeIssue("warning", table, rowNo, field.name, `正则无效：${rule.arg}`);
            }
            return null;
        }

        case "size": {
            if (empty) return null;
            const [lowText, highText] = (rule.arg ?? "").split("-");
            const length = Array.isArray(value) ? value.length : String(value).length;
            const low = Number(lowText);
            const high = Number(highText);
            if (Number.isFinite(low) && length < low) {
                return makeIssue("warning", table, rowNo, field.name, `长度 ${length} 小于 ${low}`);
            }
            if (Number.isFinite(high) && length > high) {
                return makeIssue("warning", table, rowNo, field.name, `长度 ${length} 大于 ${high}`);
            }
            return null;
        }

        case "ref":
            // 引用校验需要全局索引，放到第二遍做。
            return null;

        default:
            return null;
    }
}

/**
 * 跨表引用校验。
 *
 * 值可以是单个键，也可以是「键1|键2」这种竖线分隔的多引用。
 * `#ref=Building` 时只查一张表；`#ref=Building,Ministry` 时任一表命中即通过。
 *
 * 默认把引用错误记为 warning：数据问题不该阻塞整批导出，
 * 但必须在报告里显眼地列出来。配置 blockingLevels 可改成 error。
 */
function validateReferences(
    table: Table,
    indices: Map<string, Set<string>>,
    issues: Issue[],
): void {
    for (const field of table.fields) {
        if (!field.exported) continue;
        const refRule = field.validators.find((v) => v.kind === "ref");
        if (!refRule || !refRule.arg) continue;

        // 支持多目标：`Building,Ministry`
        const targets = refRule.arg.split(",").map((s) => s.trim()).filter(Boolean);
        const known = targets.filter((t) => indices.has(t));
        if (known.length === 0) {
            issues.push({
                level: "warning",
                table: table.name,
                sheet: table.sheet,
                field: field.name,
                message: `引用的表不存在：${refRule.arg}`,
            });
            continue;
        }

        for (let i = 0; i < table.rows.length; i += 1) {
            const row = table.rows[i];
            if (!row) continue;
            const value = getPath(row, field.name);
            if (value === undefined || value === null || value === "") continue;
            for (const part of splitRefs(String(value))) {
                const hit = known.some((t) => indices.get(t)?.has(part));
                if (!hit) {
                    issues.push({
                        level: "warning",
                        table: table.name,
                        sheet: table.sheet,
                        rowIndex: i + 1 + DATA_ROW_OFFSET,
                        field: field.name,
                        message: `引用的 ${known.join("/")}.${part} 不存在`,
                    });
                }
            }
        }
    }
}

/** 拆多引用。支持顿号、逗号、竖线。 */
export function splitRefs(text: string): string[] {
    return text
        .split(/[、,|]/)
        .map((s) => s.trim())
        .filter(Boolean);
}

/** 唯一性校验。只查标了 #unique 或作为主键的字段。 */
function validateUnique(table: Table, issues: Issue[]): void {
    const fieldNames = new Set(table.fields.map((f) => f.name));
    // 字典表与分组表的 id 天然重复，不做单一 id 唯一校验。
    // 判据：存在 `key` 列（字典的键），或存在 `group` / `position_total`（分组列）。
    const isDictOrGrouped =
        fieldNames.has("key") ||
        fieldNames.has("group") ||
        fieldNames.has("position_total");

    const uniqueFields = table.fields.filter(
        (f) => f.exported && f.validators.some((v) => v.kind === "unique"),
    );
    const keyName = table.keyField ?? (table.mode !== "single" ? "id" : null);
    if (keyName && !uniqueFields.some((f) => f.name === keyName)) {
        const keyField = table.fields.find((f) => f.name === keyName);
        if (keyField) uniqueFields.push(keyField);
    }

    for (const field of uniqueFields) {
        // 字典表与分组表的 id 天然重复，跳过。
        if (isDictOrGrouped && (field.name === "id" || field.name === keyName)) {
            continue;
        }
        const seen = new Map<string, number>();
        for (let i = 0; i < table.rows.length; i += 1) {
            const row = table.rows[i];
            if (!row) continue;
            const value = getPath(row, field.name);
            if (value === undefined || value === null || value === "") continue;
            const key = String(value);
            const prev = seen.get(key);
            if (prev !== undefined) {
                issues.push({
                    level: "error",
                    table: table.name,
                    sheet: table.sheet,
                    rowIndex: i + 1 + DATA_ROW_OFFSET,
                    field: field.name,
                    message: `值重复：${key}（首次出现在第 ${prev} 行）`,
                });
            } else {
                seen.set(key, i + 1);
            }
        }
    }
}

function getPath(row: Record<string, unknown>, path: string): unknown {
    const parts = path.split(".");
    let cursor: unknown = row;
    for (const part of parts) {
        if (cursor === null || cursor === undefined || typeof cursor !== "object") return undefined;
        cursor = (cursor as Record<string, unknown>)[part];
    }
    return cursor;
}

function makeIssue(
    level: Issue["level"],
    table: Table,
    rowIndex: number,
    field: string,
    message: string,
): Issue {
    // rowIndex 是数据行序号（从 1 起）。报告里给 Excel 实际行号，方便直接定位：
    // 表头五行，所以实际行号 = 数据序号 + 4。
    return {
        level,
        table: table.name,
        sheet: table.sheet,
        rowIndex: rowIndex + DATA_ROW_OFFSET,
        field,
        message,
    };
}

function summarize(
    tableSet: TableSet,
    issues: Issue[],
): Array<{ table: string; errors: number; warnings: number }> {
    const rows = tableSet.tables.map((t) => ({ table: t.name, errors: 0, warnings: 0 }));
    const byName = new Map(rows.map((r) => [r.table, r]));
    for (const issue of issues) {
        const row = issue.table ? byName.get(issue.table) : undefined;
        if (!row) continue;
        if (issue.level === "error") row.errors += 1;
        else if (issue.level === "warning") row.warnings += 1;
    }
    return rows;
}
