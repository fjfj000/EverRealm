/**
 * 旧 JSON → 规范 xlsx。一次性迁移用。
 *
 * 迁移规则（规范第 15 节）：
 *   - 结构性字段改英文小写下划线；长描述字段第 2 行留空，不导出
 *   - 类型按值的实际类型推断：全整数 → int，出现小数 → float，其余 string
 *   - 每个表一个 sheet，五行表头
 *   - 字典改纵向 key/value
 *
 * 迁移后 xlsx 成为权威源，旧 JSON 保留在 config/legacy/ 作对照。
 */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import ExcelJS from "exceljs";
import { mkdir } from "node:fs/promises";
import { dirname } from "node:path";

/** 字段名映射。从 tools/config/config/field-map.json 加载，迁移器与导出器共用。 */
let fieldMapCache: Record<string, string> | null = null;

function loadFieldMap(): Record<string, string> {
    if (fieldMapCache) return fieldMapCache;
    const candidates = [
        resolve(process.cwd(), "tools/config/config/field-map.json"),
        resolve(process.cwd(), "config/field-map.json"),
        resolve(process.cwd(), "../config/field-map.json"),
    ];
    for (const path of candidates) {
        try {
            fieldMapCache = JSON.parse(readFileSync(path, "utf8")) as Record<string, string>;
            return fieldMapCache;
        } catch {
            // 试下一个。
        }
    }
    fieldMapCache = {};
    return fieldMapCache;
}

/** 查字段英文名。查不到返回 undefined。 */
function mappedField(key: string): string | undefined {
    return loadFieldMap()[key];
}

/** 明确不导出的中文列。只在「表已经有其他导出列」时才生效。 */
const DESCRIPTIVE = new Set([
    "说明", "备注", "约束与失败", "动作限制", "收益方式", "动作收益",
    "动作消耗", "重心", "开启方式", "口径", "待定", "note", "特征",
    "这段时间主要做什么", "进入条件", "掉档", "加成内容", "练习限制",
    "从哪里来", "作用", "用在哪里", "加成方式", "效果",
]);

/**
 * 判断某个字段是否应该导出。
 *
 * 三步：
 *   1. 有英文映射 → 导出
 *   2. 命中描述黑名单 → 不导出
 *   3. 其余按值判断：长文本不导出，短值用兜底名导出
 *
 * 注意：黑名单里的词如果整张表都没有别的可导出列，仍会导出——
 * 否则「项 / 规则 / 说明」这种真数据表会被整张丢掉。
 */
function shouldExport(key: string, values: unknown[], tableHasOther: boolean): boolean {
    if (mappedField(key)) return true;
    const descriptive = DESCRIPTIVE.has(key) || isDescriptiveValue(values);
    if (!descriptive) return true;
    // 描述性字段：只有这张表还有别的可导出列时才排除。
    return !tableHasOther;
}

/**
 * 英文名兜底。源名本身是合法英文就驼峰转下划线，否则用列号。
 * 绝不产生中文列名。
 */
function snakeFallback(key: string, index: number): string {
    if (/^[A-Za-z_][A-Za-z0-9_.]*$/.test(key)) {
        return key.replace(/(?<!^)(?=[A-Z])/g, "_").toLowerCase();
    }
    return `field_${index}`;
}

/** 推断类型并给出 Excel 第 3 行写法。 */
function inferType(values: unknown[]): string {
    const nonEmpty = values.filter((v) => v !== null && v !== undefined && v !== "");
    if (nonEmpty.length === 0) return "string";
    const allNumber = nonEmpty.every((v) => typeof v === "number");
    if (allNumber) {
        const allInt = nonEmpty.every((v) => Number.isInteger(v as number));
        return allInt ? "int" : "float";
    }
    const allBool = nonEmpty.every((v) => typeof v === "boolean");
    if (allBool) return "bool";
    const allArray = nonEmpty.every((v) => Array.isArray(v));
    if (allArray) {
        const flat = nonEmpty.flat() as unknown[];
        const inner = inferType(flat);
        return `${inner}[]`;
    }
    return "string";
}

/** 值转 Excel 单元格内容。数组用竖线分隔。 */
function toCell(value: unknown): string | number | boolean {
    if (value === null || value === undefined) return "";
    if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") {
        return value;
    }
    if (Array.isArray(value)) return value.map((v) => String(v)).join("|");
    return JSON.stringify(value);
}

/** 一个「表」的描述：名称 + 行数组。 */
interface TableLike {
    name: string;
    rows: Array<Record<string, unknown>>;
}

/**
 * 把「行里某个字段是纯字典」的表展开成纵向行。
 *
 * `[{"职位":"君主","权重":{"沉毅":20,"聪慧":15}}]`
 *   → `[{"职位":"君主","人格":"沉毅","权重":20}, {"职位":"君主","人格":"聪慧","权重":15}]`
 *
 * 只处理一层字典，且要求除该字段外其余字段都是标量。
 * 判定条件：至少一行有字典字段，且字典的键是中文（人格名、属性名这类）。
 */
function expandDictRows(rows: Array<Record<string, unknown>>): Array<Record<string, unknown>> {
    if (rows.length === 0) return rows;
    // 找出所有「值是纯字典」的字段。
    const dictKeys = new Set<string>();
    for (const row of rows) {
        for (const [key, value] of Object.entries(row)) {
            if (value && typeof value === "object" && !Array.isArray(value)) {
                const values = Object.values(value as Record<string, unknown>);
                const names = Object.keys(value);
                // 只有「键像数据值」（非英文标识符）时才当字典展开成行。
                // settlement 这种键是 jun / capitalXian 的，交给 flattenRow 拍平成列。
                const looksLikeFieldNames = names.every((n) => /^[A-Za-z_][A-Za-z0-9_]*$/.test(n));
                if (
                    !looksLikeFieldNames &&
                    values.every((v) => typeof v === "number" || typeof v === "string")
                ) {
                    dictKeys.add(key);
                }
            }
        }
    }
    if (dictKeys.size === 0) return rows;
    // 只支持单字典字段，多个字典会打架。
    const dictKey = [...dictKeys][0] as string;

    const out: Array<Record<string, unknown>> = [];
    for (const row of rows) {
        const dict = row[dictKey];
        if (!dict || typeof dict !== "object" || Array.isArray(dict)) {
            out.push(row);
            continue;
        }
        const base: Record<string, unknown> = {};
        for (const [k, v] of Object.entries(row)) {
            if (k !== dictKey) base[k] = v;
        }
        for (const [k, v] of Object.entries(dict as Record<string, unknown>)) {
            out.push({ ...base, key: k, [dictKey]: v });
        }
    }
    return out;
}

/**
 * 把一行里的嵌套对象/数组拍平成点号键。
 *
 * `{settlement:{jun:4}}` → `{"settlement.jun":4}`
 * `{unitQ:[5,3,2]}`      → `{"unitQ":"5|3|2"}`
 *
 * 只拍平一层对象与数组；数组里的对象保持 JSON 串，因为 Excel 无法表达对象数组。
 */
export function flattenRow(row: Record<string, unknown>, prefix = ""): Record<string, unknown> {
    const flat: Record<string, unknown> = {};
    for (const [key, value] of Object.entries(row)) {
        const path = prefix ? `${prefix}.${key}` : key;
        if (value && typeof value === "object" && !Array.isArray(value)) {
            Object.assign(flat, flattenRow(value as Record<string, unknown>, path));
            continue;
        }
        flat[path] = value;
    }
    return flat;
}

/** 从旧 JSON 里找出所有可迁移的表。 */
export function extractTables(doc: Record<string, unknown>): {
    tables: TableLike[];
    singles: Array<{ name: string; data: Record<string, unknown> }>;
    skipped: string[];
} {
    const tables: TableLike[] = [];
    const singles: Array<{ name: string; data: Record<string, unknown> }> = [];
    const skipped: string[] = [];

    // 形态 A：{"表": {"行动": {"列": [...], "行": [...]}}}
    const inner = doc["表"];
    if (inner && typeof inner === "object" && !Array.isArray(inner)) {
        for (const [name, value] of Object.entries(inner as Record<string, unknown>)) {
            if (
                value &&
                typeof value === "object" &&
                Array.isArray((value as Record<string, unknown>)["行"])
            ) {
                const rows = (value as Record<string, unknown>)["行"] as Array<Record<string, unknown>>;
                tables.push({ name, rows });
            } else {
                skipped.push(name);
            }
        }
        return { tables, singles, skipped };
    }

    // 形态 B：顶层每个键是表名，值是对象数组
    for (const [name, value] of Object.entries(doc)) {
        if (["version", "note", "title", "口径", "说明", "待定", "表顺序", "经验曲线"].includes(name)) {
            continue;
        }
        if (Array.isArray(value) && value.every((v) => v && typeof v === "object" && !Array.isArray(v))) {
            tables.push({ name, rows: value as Array<Record<string, unknown>> });
            continue;
        }
        // 形态 C：字典（值是字符串数组或对象），转成纵向行
        if (value && typeof value === "object" && !Array.isArray(value)) {
            const entries = Object.entries(value as Record<string, unknown>);
            const isDictOfArrays = entries.every(([, v]) => Array.isArray(v));
            if (isDictOfArrays) {
                const rows: Array<Record<string, unknown>> = [];
                for (const [key, list] of entries) {
                    for (const item of list as unknown[]) {
                        rows.push({ group: key, value: item });
                    }
                }
                tables.push({ name, rows });
                continue;
            }
            const isDictOfObjects = entries.every(
                ([, v]) => v && typeof v === "object" && !Array.isArray(v),
            );
            if (isDictOfObjects) {
                const rows: Array<Record<string, unknown>> = [];
                for (const [key, obj] of entries) {
                    for (const [k2, v2] of Object.entries(obj as Record<string, unknown>)) {
                        rows.push({ group: key, key: k2, value: v2 });
                    }
                }
                tables.push({ name, rows });
                continue;
            }
            // 其余对象当单例表
            singles.push({ name, data: value as Record<string, unknown> });
            continue;
        }
        // 标量字段收集进 single 表
        if (typeof value === "number" || typeof value === "string" || typeof value === "boolean") {
            skipped.push(name);
        }
    }
    return { tables, singles, skipped };
}

/** 写一个表的 sheet。 */
function writeSheet(workbook: ExcelJS.Workbook, input: TableLike): void {
    // 字典字段先展开成纵向行，再按普通表处理。
    const table: TableLike = { name: input.name, rows: expandDictRows(input.rows) };
    // 只保留应导出的列
    const allKeys = new Set<string>();
    for (const row of table.rows) {
        for (const key of Object.keys(flattenRow(row))) allKeys.add(key);
    }
    const ordered = [...allKeys];
    // 先判断每个字段的值形态，再决定整表哪些列导出。
    const valueMap = new Map<string, unknown[]>();
    for (const key of ordered) {
        valueMap.set(key, table.rows.map((r) => flattenRow(r)[key]));
    }
    // 「这张表有没有明确可导出的列」：有英文映射就算有。
    const hasNamedColumn = ordered.some((k) => mappedField(k) !== undefined);
    const exported = ordered.filter((k) => shouldExport(k, valueMap.get(k) ?? [], hasNamedColumn));
    const descriptive = ordered.filter((k) => !exported.includes(k));
    // 导出列在前，描述列在后，方便策划看。
    const columns = [...exported, ...descriptive];

    const sheet = workbook.addWorksheet(safeSheetName(table.name));
    const labelRow = sheet.getRow(1);
    const nameRow = sheet.getRow(2);
    const typeRow = sheet.getRow(3);
    const commentRow = sheet.getRow(4);

    columns.forEach((key, index) => {
        const col = index + 1;
        const values = valueMap.get(key) ?? [];
        // 第 1 行中文显示名，第 2 行英文字段名，第 3 行类型，第 4 行注释。
        labelRow.getCell(col).value = key;
        if (exported.includes(key)) {
            // 第 2 行必须是英文标识符，中文源名在这里翻译。
            const englishName = mappedField(key) ?? snakeFallback(key, index);
            nameRow.getCell(col).value = englishName;
            typeRow.getCell(col).value = inferType(values);
            commentRow.getCell(col).value = "";
        } else {
            // 第 2 行留空 → 不导出，只留在 Excel 给人看。
            nameRow.getCell(col).value = "";
            typeRow.getCell(col).value = "";
            commentRow.getCell(col).value = "说明列，不导出";
        }
    });

    table.rows.forEach((row, rowIndex) => {
        const excelRow = sheet.getRow(rowIndex + 5);
        const flat = flattenRow(row);
        columns.forEach((key, colIndex) => {
            excelRow.getCell(colIndex + 1).value = toCell(flat[key]);
        });
    });

    // 冻结前四行，方便滚动。
    sheet.views = [{ state: "frozen", ySplit: 4 }];
    labelRow.font = { bold: true };
    nameRow.font = { bold: true, color: { argb: "FF1F4E79" } };
    typeRow.font = { italic: true, color: { argb: "FF7F7F7F" } };
}

function isDescriptiveValue(values: unknown[]): boolean {
    const nonEmpty = values.filter((v) => v !== null && v !== undefined && v !== "");
    if (nonEmpty.length === 0) return false;
    const avg =
        nonEmpty.reduce<number>((sum, v) => sum + String(v).length, 0) / nonEmpty.length;
    return avg > 20;
}

/** Excel sheet 名不能超过 31 字符，且不能含特殊符号。 */
function safeSheetName(name: string): string {
    const cleaned = name.replace(/[\\/:*?"<>|]/g, "_");
    return cleaned.slice(0, 31) || "Sheet";
}

/** 迁移一个 JSON 文件到 xlsx。 */
export async function migrateJsonToXlsx(input: string, output: string): Promise<void> {
    const { readFile } = await import("node:fs/promises");
    const raw = await readFile(input, "utf8");
    const doc = JSON.parse(raw) as Record<string, unknown>;
    const { tables, singles } = extractTables(doc);

    const workbook = new ExcelJS.Workbook();
    for (const table of tables) {
        writeSheet(workbook, table);
    }
    // 单例表：一行数据，sheet 名加 _Global 后缀。
    for (const single of singles) {
        writeSheet(workbook, {
            name: `${single.name}_Global`,
            rows: [single.data],
        });
    }
    // 说明 sheet：加 # 前缀，工具会跳过。
    const notes = doc["口径"] ?? doc["说明"];
    if (Array.isArray(notes)) {
        const sheet = workbook.addWorksheet("#说明");
        notes.forEach((text, index) => {
            sheet.getCell(index + 1, 1).value = String(text);
        });
        sheet.getColumn(1).width = 100;
    }

    await mkdir(dirname(output), { recursive: true });
    await workbook.xlsx.writeFile(output);
}
