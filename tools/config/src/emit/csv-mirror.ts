/**
 * TableSet → csv 镜像。
 *
 * 只为让 xlsx 的改动能在 git 里 diff。不参与导出，不作为数据源。
 *
 * 规格（规范第 10.1 节）：
 *   - UTF-8 无 BOM
 *   - 逗号分隔
 *   - 表头只含字段名，不含中文名与类型
 *   - 有 id 按 id 排序，保证 diff 稳定
 *   - 浮点保留 6 位并去尾零
 *   - 单元格内换行转义为字面量 \n
 */
import { mkdir, writeFile } from "node:fs/promises";
import { join } from "node:path";

import type { Row, Table, TableSet } from "../schema/types.js";

/** 一行的字段值转 csv 单元格。 */
function cell(value: unknown): string {
    if (value === null || value === undefined) return "";
    if (typeof value === "number") {
        // 浮点统一 6 位去尾零；整数原样。
        if (Number.isInteger(value)) return String(value);
        return value.toFixed(6).replace(/\.?0+$/, "");
    }
    if (typeof value === "boolean") return value ? "true" : "false";
    if (Array.isArray(value)) return value.map((v) => cell(v)).join("|");
    if (typeof value === "object") return JSON.stringify(value);
    const text = String(value);
    // 换行转义，避免破坏 csv 行结构。
    return text.replace(/\r\n/g, "\\n").replace(/\n/g, "\\n");
}

/** 需要加引号的情况：含逗号、引号、或首尾空格。 */
function quote(text: string): string {
    if (/[",]/.test(text) || text !== text.trim()) {
        return `"${text.replace(/"/g, '""')}"`;
    }
    return text;
}

/** 取嵌套路径的值。`pos.x` 从 `{pos:{x:1}}` 取 1。 */
function getPath(row: Row, path: string): unknown {
    const parts = path.split(".");
    let cursor: unknown = row;
    for (const part of parts) {
        if (cursor === null || cursor === undefined || typeof cursor !== "object") {
            return undefined;
        }
        cursor = (cursor as Record<string, unknown>)[part];
    }
    return cursor;
}

/** 一张表转 csv 文本。 */
export function tableToCsv(table: Table): string {
    const fields = table.fields.filter((f) => f.exported);
    const names = fields.map((f) => f.name);
    const header = names.map((n) => quote(n)).join(",");

    // 有 id 时按 id 排序，让产物与表内行序无关，diff 才稳定。
    const rows = [...table.rows];
    if (table.mode !== "single" && names.includes("id")) {
        rows.sort((a, b) => String(a["id"] ?? "").localeCompare(String(b["id"] ?? "")));
    }

    const lines = [header];
    for (const row of rows) {
        const cells = names.map((name) => quote(cell(getPath(row, name))));
        lines.push(cells.join(","));
    }
    return lines.join("\n") + "\n";
}

/** 写一个表的 csv 镜像。文件名用 `表名_sheet名.csv`。 */
export async function writeCsvMirror(tableSet: TableSet, dir: string): Promise<string[]> {
    const written: string[] = [];
    const used = new Map<string, string>();
    await mkdir(dir, { recursive: true });

    for (const table of tableSet.tables) {
        // 表名与 sheet 名相同时只留一个，避免 ActionNote_ActionNote.csv 这种冗余。
        // 不同时才用「表名_sheet名」，因为一个工作簿可能有同名表来自不同 sheet。
        const safeSheet = table.sheet.replace(/[\\/:*?"<>|]/g, "_");
        let base = table.name === table.sheet ? table.name : `${table.name}_${safeSheet}`;

        // 防撞：同一工作簿里两个 sheet 映射到同一表名时，后者加序号。
        const existing = used.get(base);
        if (existing !== undefined && existing !== table.sheet) {
            let index = 2;
            while (used.has(`${base}_${index}`)) index += 1;
            base = `${base}_${index}`;
        }
        used.set(base, table.sheet);

        const path = join(dir, `${base}.csv`);
        await writeFile(path, tableToCsv(table), "utf8");
        written.push(path);
    }
    return written;
}
