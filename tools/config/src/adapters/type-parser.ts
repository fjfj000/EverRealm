/**
 * 类型声明解析。把 Excel 第 2 行（字段名）与第 3 行（类型）转成 Field。
 *
 * 第 2 行写法：`id`、`#remark`、`pos.x`、`[skills.id]`
 * 第 3 行写法：`string`、`int#required`、`string#ref=Building`、`map<string,int>`
 *
 * 分隔符统一用 `#`，与规范一致。声明里不出现空格。
 */
import type { Field, FieldType, TypeSpec, Validator } from "../schema/types.js";

const BASE_TYPES: ReadonlySet<string> = new Set<FieldType>([
    "int",
    "long",
    "float",
    "double",
    "bool",
    "string",
    "text",
    "datetime",
    "enum",
    "struct",
]);

/** 把 `int[]?` 这类声明拆成结构。解析失败返回 null，由调用方按 string 兜底并报警告。 */
export function parseType(raw: string): TypeSpec | null {
    if (!raw) return null;
    let text = raw.trim();
    if (!text) return null;

    // 字典：map<string, int>
    const mapMatch = /^map<\s*([^,]+)\s*,\s*([^>]+)\s*>$/.exec(text);
    if (mapMatch) {
        const [, , valueType] = mapMatch;
        return {
            base: "struct",
            isArray: false,
            isNullable: false,
            namedType: "map",
            mapValue: (valueType ?? "").trim(),
        };
    }

    let isNullable = false;
    if (text.endsWith("?")) {
        isNullable = true;
        text = text.slice(0, -1);
    }

    let isArray = false;
    while (text.endsWith("[]")) {
        isArray = true;
        text = text.slice(0, -2);
    }

    // 枚举与结构可以带名字：enum#CombatStyle 已在 # 之后，不在类型本体里。
    // 这里只处理基础类型与自定义结构名。
    if (BASE_TYPES.has(text)) {
        return { base: text as FieldType, isArray, isNullable };
    }
    // 不认识的类型名按结构处理，交由引用校验决定是否存在。
    return { base: "struct", isArray, isNullable, namedType: text };
}

/** 从 `int#required#range=1-100` 拆出类型与校验器。 */
export function parseFieldType(raw: string): { type: TypeSpec | null; validators: Validator[] } {
    if (!raw) return { type: null, validators: [] };
    const parts = raw.split("#").map((p) => p.trim()).filter(Boolean);
    if (parts.length === 0) return { type: null, validators: [] };

    const type = parseType(parts[0] ?? "");
    const validators: Validator[] = [];
    for (const part of parts.slice(1)) {
        const [head, ...rest] = part.split("=");
        const arg = rest.join("=");
        const kind = (head ?? "").trim() as Validator["kind"];
        switch (kind) {
            case "range":
            case "ref":
            case "set":
            case "regex":
            case "size":
                validators.push({ kind, arg });
                break;
            case "required":
            case "unique":
            case "key":
            case "inline":
                validators.push({ kind });
                break;
            default:
                // 未知校验器不报错，记为 info 级问题由上层处理。
                break;
        }
    }
    return { type, validators };
}

/**
 * 字段名解析。返回导出用的字段名与是否嵌套/数组。
 *
 * `pos.x`      → path `["pos","x"]`，数组 false
 * `[skills.id]`→ path `["skills","id"]`，数组 true
 * `#remark`    → exported false
 */
export function parseFieldName(raw: string): {
    name: string;
    path: string[];
    isArray: boolean;
    exported: boolean;
} {
    let text = (raw ?? "").trim();
    let exported = true;
    if (text.startsWith("#")) {
        exported = false;
        text = text.slice(1);
    }
    let isArray = false;
    if (text.startsWith("[") && text.endsWith("]")) {
        isArray = true;
        text = text.slice(1, -1);
    }
    const path = text.split(".").filter(Boolean);
    return { name: text, path, isArray, exported };
}

/** 由表头两行构造 Field。任一为空则该列不导出。 */
export function buildField(nameRow: string, typeRow: string, labelRow = "", commentRow = ""): Field {
    const parsed = parseFieldName(nameRow);
    const { type, validators } = parseFieldType(typeRow);
    // 第 2 行没字段名，或第 3 行没类型，都不导出。
    const exported = parsed.exported && parsed.name.length > 0 && type !== null;
    return {
        name: parsed.name,
        label: labelRow || undefined,
        comment: commentRow || undefined,
        type: exported ? type : null,
        validators,
        exported,
    };
}
