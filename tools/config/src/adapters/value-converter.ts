/**
 * 单元格值 → JSON 值的转换。
 *
 * 原则：能转就转，转不了记警告并按 string 兜底，绝不抛异常中断导出。
 * 这是规范里「数据性问题一律警告，不阻塞」的落点。
 */
import type { Issue, TypeSpec } from "../schema/types.js";

/** 转换结果。`ok` 为 false 时上层记一条警告，仍用 `value`。 */
export interface ConvertResult {
    value: unknown;
    ok: boolean;
    message?: string;
}

/** 数组分隔符。规范第 4.4 节定的是竖线。 */
const ARRAY_SEP = "|";

/** 布尔接受的真假字面量。数字与中文也算，避免策划填错就报错。 */
const TRUE_WORDS = new Set(["true", "1", "是", "yes", "y", "真"]);
const FALSE_WORDS = new Set(["false", "0", "否", "no", "n", "假", ""]);

/** 把空值统一成 null。空字符串、纯空格、null、undefined 都算空。 */
export function isEmpty(value: unknown): boolean {
    if (value === null || value === undefined) return true;
    if (typeof value === "string") return value.trim() === "";
    return false;
}

/**
 * 按类型转换单个值。
 * @param raw 单元格原始值
 * @param spec 类型声明
 * @param where 用于问题定位，如 `Action!A001.id`
 */
export function convertValue(raw: unknown, spec: TypeSpec, where: string): ConvertResult {
    if (isEmpty(raw)) {
        if (spec.isNullable) return { value: null, ok: true };
        // 空值本身不是错误：只有标了 #required 的字段才该报。
        // 这里返回类型零值但不记警告，避免「可选字段留空」刷出上百条噪音。
        return { value: zeroValue(spec), ok: true };
    }

    if (spec.isArray) {
        return convertArray(raw, spec, where);
    }
    return convertScalar(raw, spec, where);
}

function convertArray(raw: unknown, spec: TypeSpec, where: string): ConvertResult {
    // Excel 里已经拆成多个单元格数组时，exceljs 会给出非字符串。
    // 这里只处理单格竖线分隔的写法。
    const text = String(raw);
    const parts = text.split(ARRAY_SEP);
    const items: unknown[] = [];
    let ok = true;
    const messages: string[] = [];
    for (let i = 0; i < parts.length; i += 1) {
        const part = parts[i] ?? "";
        if (isEmpty(part)) continue;
        const scalarSpec: TypeSpec = { ...spec, isArray: false };
        const result = convertScalar(part, scalarSpec, `${where}[${i}]`);
        if (!result.ok) {
            ok = false;
            if (result.message) messages.push(result.message);
        }
        items.push(result.value);
    }
    return { value: items, ok, message: messages.join("；") || undefined };
}

function convertScalar(raw: unknown, spec: TypeSpec, where: string): ConvertResult {
    switch (spec.base) {
        case "int":
        case "long": {
            const n = toNumber(raw);
            if (n === null || !Number.isInteger(n)) {
                return { value: String(raw), ok: false, message: `${where} 不是整数：${String(raw)}` };
            }
            return { value: n, ok: true };
        }
        case "float":
        case "double": {
            const n = toNumber(raw);
            if (n === null) {
                return { value: String(raw), ok: false, message: `${where} 不是数值：${String(raw)}` };
            }
            return { value: n, ok: true };
        }
        case "bool": {
            const text = String(raw).trim().toLowerCase();
            if (TRUE_WORDS.has(text)) return { value: true, ok: true };
            if (FALSE_WORDS.has(text)) return { value: false, ok: true };
            return {
                value: Boolean(raw),
                ok: false,
                message: `${where} 不是布尔：${String(raw)}`,
            };
        }
        case "datetime": {
            const text = String(raw).trim();
            const date = new Date(text);
            if (Number.isNaN(date.getTime())) {
                return { value: text, ok: false, message: `${where} 不是时间：${text}` };
            }
            return { value: date.toISOString(), ok: true };
        }
        case "text":
        case "string":
        case "enum":
        case "struct":
        default:
            return { value: String(raw), ok: true };
    }
}

/** 数字解析。容忍千分位逗号与全角数字之外的一切非数值。 */
function toNumber(raw: unknown): number | null {
    if (typeof raw === "number") return Number.isFinite(raw) ? raw : null;
    if (typeof raw === "boolean") return raw ? 1 : 0;
    const text = String(raw).replace(/,/g, "").trim();
    if (!text) return null;
    const n = Number(text);
    return Number.isFinite(n) ? n : null;
}

function zeroValue(spec: TypeSpec): unknown {
    if (spec.isNullable) return null;
    if (spec.isArray) return [];
    switch (spec.base) {
        case "int":
        case "long":
        case "float":
        case "double":
            return 0;
        case "bool":
            return false;
        default:
            return "";
    }
}

/** 把转换失败汇总成问题列表，供报告使用。 */
export function toIssue(
    result: ConvertResult,
    table: string,
    sheet: string,
    rowIndex: number,
    field: string,
): Issue | null {
    if (result.ok || !result.message) return null;
    return {
        level: "warning",
        table,
        sheet,
        rowIndex,
        field,
        message: result.message,
    };
}
