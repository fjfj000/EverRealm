/**
 * Excel → TableSet。
 *
 * 表头五行（规范第 4.1 节）：
 *   1 中文显示名（可空）
 *   2 字段名（英文小写下划线，`#` 前缀表示不导出）
 *   3 类型（`int`、`string#ref=Region`、`map<string,int>`）
 *   4 注释（可空）
 *   5 起数据
 *
 * 嵌套：字段名用点号（`settlement.jun`），导出时展开成嵌套对象。
 * 子表：sheet 名以主表名 + `_` 开头时，视为同一个表的分组数据。
 *
 * 跳过的 sheet 不报错，只记进 skipped 列表。
 */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import ExcelJS from "exceljs";

import { buildField } from "./type-parser.js";
import { convertValue } from "./value-converter.js";
import type { Issue, Table, TableMode, TableSet, Row, Field } from "../schema/types.js";

/** 表头行号（1 起）。 */
export const HEADER_ROWS = { label: 1, name: 2, type: 3, comment: 4 } as const;
/** 数据起始行。 */
export const DATA_START_ROW = 5;

/** 不导出 sheet 的前缀。规范第 4.5 节。 */
const SKIP_PREFIXES = ["#", "_"];

// ---------- sheet 与字段名映射 ----------

interface SheetEntry {
    table: string;
    fields: Record<string, string>;
}

type SheetMap = Record<string, SheetEntry>;

let cache: SheetMap | null = null;

/** 读映射表。找不到文件时返回空表，全部走兜底。 */
export function loadSheetMap(): SheetMap {
    if (cache) return cache;
    const candidates = [
        resolve(process.cwd(), "tools/config/config/sheet-map.json"),
        resolve(process.cwd(), "config/sheet-map.json"),
        resolve(process.cwd(), "../config/sheet-map.json"),
    ];
    for (const path of candidates) {
        try {
            const text = readFileSync(path, "utf8");
            cache = parseSheetMap(JSON.parse(text) as Record<string, unknown>);
            return cache;
        } catch {
            // 试下一个候选路径。
        }
    }
    cache = {};
    return cache;
}

function parseSheetMap(parsed: Record<string, unknown>): SheetMap {
    const map: SheetMap = {};
    for (const [sheet, value] of Object.entries(parsed)) {
        if (sheet.startsWith("_")) continue;
        if (typeof value === "string") {
            map[sheet] = { table: value, fields: {} };
            continue;
        }
        if (value && typeof value === "object" && !Array.isArray(value)) {
            const obj = value as Record<string, unknown>;
            const table = typeof obj["表名"] === "string" ? obj["表名"] : sheet;
            const rawFields = obj["字段"];
            const fields =
                rawFields && typeof rawFields === "object" && !Array.isArray(rawFields)
                    ? (rawFields as Record<string, string>)
                    : {};
            map[sheet] = { table, fields };
        }
    }
    return map;
}

/**
 * 由 sheet 名推表名。
 *
 * 未登记的 sheet 不会静默变成 TableN：返回兜底名的同时给出提示，
 * 由调用方记进 issues。静默兜底会让「表没被正确识别」藏起来。
 */
export function tableNameOf(
    sheet: string,
    fallbackIndex: number,
): { name: string; registered: boolean } {
    const entry = loadSheetMap()[sheet];
    if (entry) return { name: entry.table, registered: true };
    if (/^[A-Za-z_][A-Za-z0-9_]*$/.test(sheet)) {
        return { name: sheet.charAt(0).toUpperCase() + sheet.slice(1), registered: true };
    }
    return { name: `Table${fallbackIndex}`, registered: false };
}

/** 合法英文标识符，允许点号分段。 */
const IDENTIFIER = /^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$/;

/**
 * 字段名翻译。
 *
 * 顺序：映射表 → 本身合法英文 → `field_<列号>` 兜底。
 * 绝不产生中文标识符。
 */
export function fieldNameOf(sheet: string, rawName: string, columnIndex: number): string {
    // 先查 sheet 专属映射，再回落全局字段映射，最后才用列号兜底。
    const entry = loadSheetMap()[sheet];
    if (entry && entry.fields[rawName]) return entry.fields[rawName];
    const global = loadFieldMap()[rawName];
    if (global) return global;
    if (IDENTIFIER.test(rawName)) return rawName;
    return `field_${columnIndex}`;
}

/** 全局字段映射，从 config/field-map.json 读。 */
let fieldMapCache: Record<string, string> | null = null;

function loadFieldMap(): Record<string, string> {
    if (fieldMapCache) return fieldMapCache;
    const candidates = [
        resolve(process.cwd(), "tools/config/config/field-map.json"),
        resolve(process.cwd(), "config/field-map.json"),
    ];
    for (const path of candidates) {
        try {
            const parsed = JSON.parse(readFileSync(path, "utf8")) as Record<string, unknown>;
            // 下划线开头的键是说明性注释，不是映射条目（与 sheet-map.json 口径一致）。
            const map: Record<string, string> = {};
            for (const [key, value] of Object.entries(parsed)) {
                if (key.startsWith("_")) continue;
                if (typeof value === "string") map[key] = value;
            }
            fieldMapCache = map;
            return fieldMapCache;
        } catch {
            // 试下一个。
        }
    }
    fieldMapCache = {};
    return fieldMapCache;
}

// ---------- 读取 ----------

export interface ReadOptions {
    /** 配置版本，写进 TableSet。 */
    version?: number;
}

export interface ReadResult {
    tableSet: TableSet;
    issues: Issue[];
    skipped: Array<{ sheet: string; reason: string }>;
}

/** 读一个 xlsx 文件。 */
export async function readWorkbook(path: string, options: ReadOptions = {}): Promise<ReadResult> {
    const workbook = new ExcelJS.Workbook();
    await workbook.xlsx.readFile(path);

    const issues: Issue[] = [];
    const skipped: Array<{ sheet: string; reason: string }> = [];
    const tables: Table[] = [];
    let sheetIndex = 0;

    workbook.eachSheet((sheet) => {
        const name = sheet.name;
        sheetIndex += 1;
        if (SKIP_PREFIXES.some((p) => name.startsWith(p))) {
            skipped.push({ sheet: name, reason: "名称以 # 或 _ 开头，视为非数据 sheet" });
            return;
        }
        const layout = detectSheetLayout(sheet);
        const minRows = layout === "five" ? DATA_START_ROW : 2;
        if (sheet.rowCount < minRows) {
            skipped.push({
                sheet: name,
                reason: layout === "five" ? "行数不足表头五行，视为空表" : "只有表头没有数据",
            });
            return;
        }
        const table = readSheet(sheet, name, sheetIndex, issues, layout);
        if (table.fields.every((f) => !f.exported)) {
            skipped.push({ sheet: name, reason: "没有任何导出字段" });
            return;
        }
        tables.push(table);
    });

    return {
        tableSet: { source: path, version: options.version ?? 1, tables },
        issues,
        skipped,
    };
}

/**
 * 读一个 sheet。
 *
 * 子表识别：sheet 名形如 `PersonaWeight_split` 且存在名为 `PersonaWeight` 的 sheet 时，
 * 这张表按「分组字典」处理（group / key / value 三列）。
 * 目前只把带 `_split` 后缀的当子表，避免误判。
 */
/** 任意值转字符串。与 rawText 的区别是不限定 exceljs 的 CellValue 类型。 */
function text(value: unknown): string {
    if (value === null || value === undefined) return "";
    return String(value).trim();
}

/** 用 exceljs 的工作表判断表头格式。 */
function detectSheetLayout(sheet: ExcelJS.Worksheet): "five" | "single" {
    if (sheet.rowCount < 2) return "single";
    const secondRow: string[] = [];
    const thirdRow: string[] = [];
    for (let col = 1; col <= sheet.columnCount; col += 1) {
        secondRow.push(cellText(sheet, 2, col));
        thirdRow.push(cellText(sheet, 3, col));
    }
    // 要求第 2 行非空率过半且全是标识符，避免把数据行误判成字段名行。
    const secondFilled = secondRow.filter((v) => v !== "");
    const secondAllIdentifiers =
        secondFilled.length >= Math.max(2, secondRow.length * 0.5) &&
        secondFilled.every((v) => IDENTIFIER.test(v));
    const knownTypes = new Set([
        "int", "long", "float", "double", "bool", "string", "text", "datetime", "enum", "struct",
    ]);
    // 第 3 行也要过半非空且全是类型名，否则不是五行格式。
    const thirdFilled = thirdRow.filter((v) => v !== "");
    const thirdAllTypes =
        thirdFilled.length >= Math.max(2, thirdRow.length * 0.5) &&
        thirdFilled.every((v) => {
            const base = v.split("#")[0]?.replace(/\[\]|\?/g, "") ?? "";
            return knownTypes.has(base);
        });
    return secondAllIdentifiers && thirdAllTypes ? "five" : "single";
}

/** 单行表头时用列样本值推断类型。 */
function inferColumnType(sheet: ExcelJS.Worksheet, col: number, startRow: number): string {
    const values: unknown[] = [];
    const limit = Math.min(sheet.rowCount, startRow + 29);
    for (let r = startRow; r <= limit; r += 1) {
        const raw = sheet.getCell(r, col).value;
        if (raw !== null && raw !== undefined && raw !== "") values.push(raw);
    }
    if (values.length === 0) return "string";
    if (values.every((v) => typeof v === "number" && Number.isInteger(v))) return "int";
    if (values.every((v) => typeof v === "number")) return "float";
    if (values.every((v) => typeof v === "boolean")) return "bool";
    return "string";
}

/** 判断表头是五行规范格式还是单行简表。 */
function detectLayout(sheetName: string, rows: unknown[][]): "five" | "single" {
    if (rows.length < 2) return "single";
    const secondRow = rows[HEADER_ROWS.name] ?? [];
    const thirdRow = rows[HEADER_ROWS.type] ?? [];
    // 五行格式的特征：第 2 行是英文标识符，且第 3 行全是类型名。
    const secondAllIdentifiers =
        secondRow.length > 0 &&
        secondRow.filter((v) => text(v) !== "").every((v) => IDENTIFIER.test(text(v)));
    const knownTypes = new Set([
        "int", "long", "float", "double", "bool", "string", "text", "datetime", "enum", "struct",
    ]);
    const thirdAllTypes =
        thirdRow.filter((v) => text(v) !== "").length > 0 &&
        thirdRow
            .filter((v) => text(v) !== "")
            .every((v) => {
                const base = text(v).split("#")[0]?.replace(/\[\]|\?/g, "") ?? "";
                return knownTypes.has(base);
            });
    return secondAllIdentifiers && thirdAllTypes ? "five" : "single";
}

/** 从一列的样本值推断类型。 */
function inferTypeFromColumn(rows: unknown[][], col: number): string {
    const values = rows.map((r) => r?.[col]).filter((v) => v !== null && v !== undefined && v !== "");
    if (values.length === 0) return "string";
    if (values.every((v) => typeof v === "number" && Number.isInteger(v))) return "int";
    if (values.every((v) => typeof v === "number")) return "float";
    if (values.every((v) => typeof v === "boolean")) return "bool";
    return "string";
}


function readSheet(
    sheet: ExcelJS.Worksheet,
    sheetName: string,
    sheetIndex: number,
    issues: Issue[],
    layout: "five" | "single" = "five",
): Table {
    // exceljs 行号从 1 开始：五行格式的第 2 行是字段名；单行格式的第 1 行就是字段名。
    const nameRow = layout === "five" ? HEADER_ROWS.name : 1;
    const typeRow = layout === "five" ? HEADER_ROWS.type : -1;
    const labelRow = layout === "five" ? HEADER_ROWS.label : 1;
    const commentRow = layout === "five" ? HEADER_ROWS.comment : -1;
    const dataStart = layout === "five" ? DATA_START_ROW : 2;

    const lastCol = sheet.columnCount;
    const fields: Field[] = [];

    for (let col = 1; col <= lastCol; col += 1) {
        const label = cellText(sheet, labelRow, col);
        const rawName = cellText(sheet, nameRow, col);
        const rawType = typeRow > 0 ? cellText(sheet, typeRow, col) : "";
        const comment = commentRow > 0 ? cellText(sheet, commentRow, col) : "";
        if (!rawName && !rawType) continue;
        const name = rawName ? fieldNameOf(sheetName, rawName, col) : "";
        // 单行表头时用列值推断类型。
        const type = rawType || (layout === "single" ? inferColumnType(sheet, col, dataStart) : "");
        fields.push(buildField(name, type, label, comment));
    }

    const exported = fields.filter((f) => f.exported);
    const mode = detectMode(sheetName, exported);
    const keyField = mode === "map" ? detectKey(exported) : undefined;

    const rows: Row[] = [];
    for (let rowIndex = dataStart; rowIndex <= sheet.rowCount; rowIndex += 1) {
        const row = readRow(sheet, rowIndex, exported, sheetName, issues, layout);
        if (row === null) continue;
        if (mode !== "single" && keyField && keyMissing(row, keyField)) continue;
        rows.push(row);
    }

    const named = tableNameOf(sheetName, sheetIndex);
    if (!named.registered) {
        issues.push({
            level: "warning",
            table: named.name,
            sheet: sheetName,
            message: `sheet「${sheetName}」未在 sheet-map.json 登记，已用兜底表名 ${named.name}。字段名与表名都不会进正式产物。`,
        });
    }
    // 字段名兜底也要提示，否则 field_3 这种名字会被当成正常字段。
    const unregisteredFields = fields.filter(
        (f) => f.exported && /^field_\d+$/.test(f.name),
    );
    if (unregisteredFields.length > 0) {
        issues.push({
            level: "warning",
            table: named.name,
            sheet: sheetName,
            message: `${unregisteredFields.length} 个字段没有英文映射（${unregisteredFields
                .slice(0, 4)
                .map((f) => f.name)
                .join(", ")}）。在 field-map.json 或 sheet-map.json 里补上。`,
        });
    }

    return {
        name: named.name,
        sheet: sheetName,
        mode,
        keyField,
        fields,
        rows,
    };
}

/**
 * 读一行。返回 null 表示跳过：整行为空，或首格是 `#` 开头的注释行。
 *
 * 嵌套字段按点号路径展开，`settlement.jun` 写进 `row.settlement.jun`。
 */
function readRow(
    sheet: ExcelJS.Worksheet,
    rowIndex: number,
    exported: Field[],
    sheetName: string,
    issues: Issue[],
    layout: "five" | "single" = "five",
): Row | null {
    const firstText = cellText(sheet, rowIndex, 1);
    if (firstText.startsWith("#")) return null;

    // 字段名所在行：五行格式是第 2 行，单行格式是第 1 行。
    const nameRow = layout === "five" ? HEADER_ROWS.name : 1;
    const row: Row = {};
    let hasValue = false;
    for (let col = 1; col <= sheet.columnCount; col += 1) {
        const rawName = cellText(sheet, nameRow, col);
        if (!rawName) continue;
        const name = fieldNameOf(sheetName, rawName, col);
        const field = exported.find((f) => f.name === name);
        if (!field || !field.type) continue;
        const raw = sheet.getCell(rowIndex, col).value;
        // 空单元格仍要落一个零值：否则这一行会缺该键，
        // 程序读 row.family 拿到 undefined 而不是 ""，同一张表里结构不一致。
        if (raw !== null && raw !== undefined && raw !== "") {
            hasValue = true;
        }
        const result = convertValue(raw, field.type, `${sheetName}!${rowIndex}.${name}`);
        if (!result.ok && result.message) {
            issues.push({
                level: "warning",
                table: sheetName,
                sheet: sheetName,
                rowIndex,
                field: name,
                message: result.message,
            });
        }
        setPath(row, name.split("."), result.value);
    }
    return hasValue ? row : null;
}

/** 按点号路径写嵌套结构。路径中间层若不是对象则重建。 */
export function setPath(target: Row, path: string[], value: unknown): void {
    if (path.length === 0) return;
    let cursor: Record<string, unknown> = target;
    for (let i = 0; i < path.length - 1; i += 1) {
        const key = path[i] as string;
        const next = cursor[key];
        if (typeof next !== "object" || next === null || Array.isArray(next)) {
            cursor[key] = {};
        }
        cursor = cursor[key] as Record<string, unknown>;
    }
    cursor[path[path.length - 1] as string] = value;
}

/**
 * 判断模式。
 *
 *   sheet 名以 _KV 结尾，或有 key/value 两列 → kv
 *   sheet 名以 _Global 结尾 → single
 *   主键列标了 #key → map
 *   其余 → list
 */
function detectMode(sheetName: string, fields: Field[]): TableMode {
    const names = new Set(fields.map((f) => f.name));
    // 键值表：只有 key 与 value 两列，或 sheet 名显式标注。
    if (sheetName.endsWith("_KV")) return "kv";
    if (names.size === 2 && names.has("key") && names.has("value")) return "kv";
    if (sheetName.endsWith("_Global") || sheetName === "blocs") return "single";
    if (fields.some((f) => f.validators.some((v) => v.kind === "key"))) return "map";
    return "list";
}

function detectKey(fields: Field[]): string {
    const keyField = fields.find((f) => f.validators.some((v) => v.kind === "key"));
    return keyField?.name ?? "id";
}

function keyMissing(row: Row, keyField: string): boolean {
    const value = row[keyField];
    return value === undefined || value === null || value === "";
}

function cellText(sheet: ExcelJS.Worksheet, row: number, col: number): string {
    if (row < 1 || col < 1) return "";
    return rawText(sheet.getCell(row, col).value);
}

/** 把 exceljs 的各种单元格值形态统一成字符串。 */
export function rawText(value: ExcelJS.CellValue): string {
    if (value === null || value === undefined) return "";
    if (typeof value === "string") return value.trim();
    if (typeof value === "number" || typeof value === "boolean") return String(value);
    if (value instanceof Date) return value.toISOString();
    if (typeof value === "object") {
        const obj = value as unknown as Record<string, unknown>;
        if ("result" in obj) return rawText(obj.result as ExcelJS.CellValue);
        if ("richText" in obj) {
            const parts = obj.richText as Array<{ text: string }>;
            return parts.map((p) => p.text).join("").trim();
        }
        if ("text" in obj) return String(obj.text).trim();
        if ("error" in obj) return String(obj.error);
    }
    return String(value).trim();
}
