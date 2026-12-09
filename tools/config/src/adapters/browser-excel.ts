/**
 * 浏览器端的 xlsx 读取。
 *
 * 与 Node 版 adapters/excel.ts 逻辑一致，但用 SheetJS 在浏览器里解析。
 * 之所以另写一份而不是复用：exceljs 在浏览器里体积大且依赖 node 的 Buffer，
 * SheetJS 更轻，且能满足读取需求（写 xlsx 仍走 node 侧）。
 *
 * 表头五行、跳过规则、字段名翻译、嵌套展开全部与 Node 版对齐。
 */
import * as XLSX from "xlsx";

import { buildField } from "./type-parser.js";
import { convertValue } from "./value-converter.js";
import type { Field, Issue, Row, Table, TableMode, TableSet } from "../schema/types.js";

export const HEADER_ROWS = { label: 0, name: 1, type: 2, comment: 3 } as const;
export const DATA_START_ROW = 4;

const SKIP_PREFIXES = ["#", "_"];

interface SheetEntry {
    table: string;
    fields: Record<string, string>;
}

type SheetMap = Record<string, SheetEntry>;

let sheetMapCache: SheetMap | null = null;
let fieldMapCache: Record<string, string> | null = null;

/** 浏览器里由页面注入映射表，避免工具去读本机文件。 */
export function setMaps(sheetMap: Record<string, unknown>, fieldMap: Record<string, string>): void {
    sheetMapCache = parseSheetMap(sheetMap);
    fieldMapCache = fieldMap;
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

/** 未登记的 sheet 不静默兜底：返回是否已登记，由调用方记警告。 */
function tableNameOf(
    sheet: string,
    fallbackIndex: number,
    viewOnly = false,
): { name: string; registered: boolean } {
    const entry = sheetMapCache?.[sheet];
    if (entry) return { name: entry.table, registered: true };
    if (/^[A-Za-z_][A-Za-z0-9_]*$/.test(sheet)) {
        return { name: sheet.charAt(0).toUpperCase() + sheet.slice(1), registered: true };
    }
    // 视图页不导出，表名不会变成 JSON 键或 TS 类型名，
    // 所以直接沿用中文原名，侧栏才认得出「_公共池40条」是哪张。
    if (viewOnly) {
        return { name: sheet.replace(/^[_#]+/, "") || `Table${fallbackIndex}`, registered: false };
    }
    return { name: `Table${fallbackIndex}`, registered: false };
}

const IDENTIFIER = /^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$/;

function fieldNameOf(sheet: string, rawName: string, columnIndex: number): string {
    // 先查 sheet 专属映射，再回落全局字段映射，最后才用列号兜底。
    const entry = sheetMapCache?.[sheet];
    if (entry && entry.fields[rawName]) return entry.fields[rawName];
    const mapped = fieldMapCache?.[rawName];
    if (mapped) return mapped;
    if (IDENTIFIER.test(rawName)) return rawName;
    return `field_${columnIndex}`;
}

export interface BrowserReadResult {
    tableSet: TableSet;
    issues: Issue[];
    skipped: Array<{ sheet: string; reason: string }>;
}

/** 从 ArrayBuffer 读一个 xlsx。 */
export function readWorkbookBuffer(
    buffer: ArrayBuffer,
    sourceName: string,
    version = 1,
): BrowserReadResult {
    const workbook = XLSX.read(buffer, { type: "array" });
    const issues: Issue[] = [];
    const skipped: Array<{ sheet: string; reason: string }> = [];
    const tables: Table[] = [];
    let sheetIndex = 0;

    for (const sheetName of workbook.SheetNames) {
        sheetIndex += 1;
        // 以 _ 或 # 开头的 sheet 按规范不导出，但工作台要能看见它们：
        // 它们是策划写的说明页、公共池视图等，内容有价值。
        // 所以照样解析成表，只是标记为不导出（由调用方处理）。
        const isViewOnly = SKIP_PREFIXES.some((p) => sheetName.startsWith(p));
        const sheet = workbook.Sheets[sheetName];
        if (!sheet) continue;
        const rows = XLSX.utils.sheet_to_json<unknown[]>(sheet, {
            header: 1,
            raw: true,
            defval: "",
        });
        if (rows.length < DATA_START_ROW + 1) {
            skipped.push({ sheet: sheetName, reason: "行数不足表头五行，视为空表" });
            continue;
        }
        const table = readSheet(sheetName, rows, sheetIndex, issues, isViewOnly);
        if (table.fields.every((f) => !f.exported)) {
            skipped.push({ sheet: sheetName, reason: "没有任何导出字段" });
            continue;
        }
        if (isViewOnly) {
            skipped.push({ sheet: sheetName, reason: "名称以 # 或 _ 开头，仅查看，不导出" });
        }
        tables.push(table);
    }

    return { tableSet: { source: sourceName, version, tables }, issues, skipped };
}

function readSheet(
    sheetName: string,
    rows: unknown[][],
    sheetIndex: number,
    issues: Issue[],
    viewOnly = false,
): Table {
    // 自动识别表头格式：
    //   五行表头 → 第 2 行是英文字段名、第 3 行是类型名
    //   单行表头 → 第 2 行已经是数据，只有第 1 行有列名
    const layout = detectLayout(sheetName, rows);
    const nameRowIndex = layout === "five" ? HEADER_ROWS.name : 0;
    const typeRowIndex = layout === "five" ? HEADER_ROWS.type : -1;
    const labelRowIndex = layout === "five" ? HEADER_ROWS.label : 0;
    const commentRowIndex = layout === "five" ? HEADER_ROWS.comment : -1;
    const dataStart = layout === "five" ? DATA_START_ROW : 1;

    const headerNames = rows[nameRowIndex] ?? [];
    const headerTypes = typeRowIndex >= 0 ? (rows[typeRowIndex] ?? []) : [];
    const headerLabels = rows[labelRowIndex] ?? [];
    const headerComments = commentRowIndex >= 0 ? (rows[commentRowIndex] ?? []) : [];
    const width = Math.max(headerNames.length, headerTypes.length, headerLabels.length);

    // 单行表头时，用列里的实际值推断类型。
    const sampleRows = rows.slice(1, 30);

    const fields: Field[] = [];
    for (let col = 0; col < width; col += 1) {
        const rawName = text(headerNames[col]);
        const rawType = text(headerTypes[col]);
        if (!rawName && !rawType) continue;
        const name = rawName ? fieldNameOf(sheetName, rawName, col + 1) : "";
        const type = rawType || (layout === "single" ? inferTypeFromColumn(sampleRows, col) : "");
        fields.push(buildField(name, type, text(headerLabels[col]), text(headerComments[col])));
    }

    const exported = fields.filter((f) => f.exported);
    const mode = detectMode(sheetName, exported);
    const keyField = mode === "map" ? detectKey(exported) : undefined;

    const dataRows: Row[] = [];
    for (let r = dataStart; r < rows.length; r += 1) {
        const line = rows[r] ?? [];
        if (text(line[0]).startsWith("#")) continue;
        const row: Row = {};
        let hasValue = false;
        for (let col = 0; col < fields.length; col += 1) {
            const field = fields[col];
            if (!field || !field.exported || !field.type) continue;
            const raw = line[col];
            // 空单元格也落零值，避免同一张表里有的行缺键。
            if (raw !== null && raw !== undefined && raw !== "") hasValue = true;
            const result = convertValue(raw, field.type, `${sheetName}!${r + 1}.${field.name}`);
            if (!result.ok && result.message) {
                issues.push({
                    level: "warning",
                    table: sheetName,
                    sheet: sheetName,
                    rowIndex: r + 1,
                    field: field.name,
                    message: result.message,
                });
            }
            setPath(row, field.name.split("."), result.value);
        }
        if (!hasValue) continue;
        if (mode !== "single" && keyField) {
            const value = row[keyField];
            if (value === undefined || value === null || value === "") continue;
        }
        dataRows.push(row);
    }

    const named = tableNameOf(sheetName, sheetIndex, viewOnly);
    // 视图页不导出，不必为它刷「未登记」警告，那只会淹掉真问题。
    if (!named.registered && !viewOnly) {
        issues.push({
            level: "warning",
            table: named.name,
            sheet: sheetName,
            message: `sheet「${sheetName}」未在 sheet-map.json 登记，已用兜底表名 ${named.name}。`,
        });
    }
    const unregisteredFields = fields.filter((f) => f.exported && /^field_\d+$/.test(f.name));
    if (unregisteredFields.length > 0) {
        issues.push({
            level: "warning",
            table: named.name,
            sheet: sheetName,
            message: `${unregisteredFields.length} 个字段没有英文映射（${unregisteredFields
                .slice(0, 4)
                .map((f) => f.name)
                .join(", ")}）。`,
        });
    }

    return {
        name: named.name,
        sheet: sheetName,
        mode,
        keyField,
        fields,
        rows: dataRows,
    };
}

/** 判断表头是五行规范格式还是单行简表。 */
function detectLayout(sheetName: string, rows: unknown[][]): "five" | "single" {
    if (rows.length < 2) return "single";
    const secondRow = rows[HEADER_ROWS.name] ?? [];
    const thirdRow = rows[HEADER_ROWS.type] ?? [];
    // 五行格式的特征：第 2 行是英文标识符，且第 3 行全是类型名。
    const secondFilled = secondRow.filter((v) => text(v) !== "");
    const secondAllIdentifiers =
        secondFilled.length >= Math.max(2, secondRow.length * 0.5) &&
        secondFilled.every((v) => IDENTIFIER.test(text(v)));
    const knownTypes = new Set([
        "int", "long", "float", "double", "bool", "string", "text", "datetime", "enum", "struct",
    ]);
    const thirdFilled = thirdRow.filter((v) => text(v) !== "");
    const thirdAllTypes =
        thirdFilled.length >= Math.max(2, thirdRow.length * 0.5) &&
        thirdFilled.every((v) => {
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

function setPath(target: Row, path: string[], value: unknown): void {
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

function detectMode(sheetName: string, fields: Field[]): TableMode {
    const names = new Set(fields.map((f) => f.name));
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

function text(value: unknown): string {
    if (value === null || value === undefined) return "";
    return String(value).trim();
}
