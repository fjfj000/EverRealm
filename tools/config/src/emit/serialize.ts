/**
 * 纯序列化逻辑：TableSet → 文本。
 *
 * 不碰文件系统，浏览器与 Node 都能用。
 * 文件写入在各自的 emit/*.ts 里，依赖 node:fs。
 */
import type { Field, Table, TableSet, TypeSpec } from "../schema/types.js";

// ---------- JSON ----------

/** 一张表转成产物形态。 */
export function tableToValue(table: Table): unknown {
    if (table.mode === "single") {
        return table.rows[0] ?? {};
    }
    if (table.mode === "kv") {
        // 键值表：取 key 列作键、value 列作值，产出扁平对象。
        const out: Record<string, unknown> = {};
        for (const row of table.rows) {
            const key = row["key"];
            if (key === undefined || key === null || key === "") continue;
            out[String(key)] = row["value"];
        }
        return out;
    }
    if (table.mode === "map") {
        const key = table.keyField ?? "id";
        const out: Record<string, unknown> = {};
        for (const row of table.rows) {
            const value = row[key];
            if (value === undefined || value === null) continue;
            out[String(value)] = row;
        }
        return out;
    }
    return table.rows;
}

/** 序列化单张表的 JSON 文本。 */
export function tableToJson(table: Table, indent = 2): string {
    return JSON.stringify({ version: 1, [table.name]: tableToValue(table) }, null, indent) + "\n";
}

/** 序列化整个 TableSet。表按名称排序，保证产物稳定可比对。 */
export function serialize(tableSet: TableSet, indent = 2): string {
    const tables = [...tableSet.tables].sort((a, b) => a.name.localeCompare(b.name));
    const payload: Record<string, unknown> = { version: tableSet.version };
    for (const table of tables) {
        payload[table.name] = tableToValue(table);
    }
    return JSON.stringify(payload, null, indent) + "\n";
}

// ---------- TypeScript ----------

/** 类型声明 → TS 类型文本。 */
export function typeToTs(spec: TypeSpec | null): string {
    if (!spec) return "string";
    const inner = baseToTs(spec);
    const withArray = spec.isArray ? `${inner}[]` : inner;
    return spec.isNullable ? `${withArray} | null` : withArray;
}

function baseToTs(spec: TypeSpec): string {
    if (spec.namedType === "map") {
        const valueType = spec.mapValue ?? "string";
        return `Record<string, ${valueType}>`;
    }
    switch (spec.base) {
        case "int":
        case "long":
        case "float":
        case "double":
            return "number";
        case "bool":
            return "boolean";
        case "text":
        case "string":
        case "datetime":
        case "enum":
            return "string";
        case "struct":
            return spec.namedType ?? "Record<string, unknown>";
        default:
            return "string";
    }
}

function propertyName(name: string): string {
    return /^[A-Za-z_$][A-Za-z0-9_$]*$/.test(name) ? name : JSON.stringify(name);
}

interface NestedNode {
    type: TypeSpec | null;
    children: Map<string, NestedNode>;
    comment?: string;
}

function buildTree(fields: Field[]): NestedNode {
    const root: NestedNode = { type: null, children: new Map() };
    for (const field of fields) {
        if (!field.exported) continue;
        const path = field.name.split(".");
        let cursor = root;
        for (let i = 0; i < path.length - 1; i += 1) {
            const key = path[i] as string;
            let next = cursor.children.get(key);
            if (!next) {
                next = { type: null, children: new Map() };
                cursor.children.set(key, next);
            }
            cursor = next;
        }
        const leafKey = path[path.length - 1] as string;
        cursor.children.set(leafKey, {
            type: field.type,
            children: new Map(),
            comment: field.label ?? field.comment,
        });
    }
    return root;
}

function renderNode(node: NestedNode, indent: string): string {
    const lines: string[] = [];
    for (const [key, child] of node.children) {
        const property = propertyName(key);
        const doc = child.comment ? `${indent}/** ${child.comment} */\n` : "";
        if (child.children.size > 0) {
            lines.push(`${doc}${indent}${property}: {`);
            lines.push(renderNode(child, indent + "  "));
            lines.push(`${indent}};`);
        } else {
            lines.push(`${doc}${indent}${property}: ${typeToTs(child.type)};`);
        }
    }
    return lines.join("\n");
}

/** 生成一张表的 interface 文本。 */
export function tableToInterface(table: Table): string {
    const tree = buildTree(table.fields);
    const body = renderNode(tree, "  ");
    return [
        `/** ${table.name}（来自 sheet ${table.sheet}，${table.rows.length} 行） */`,
        `export interface ${table.name} {`,
        body,
        "}",
    ].join("\n");
}

/** 生成容器类型文本。 */
export function tableToContainer(table: Table): string {
    switch (table.mode) {
        case "single":
            return `export type ${table.name}Config = ${table.name};`;
        case "map":
            return `export type ${table.name}Config = Record<string, ${table.name}>;`;
        case "list":
        default:
            return `export type ${table.name}Config = ${table.name}[];`;
    }
}

/** 生成一张表的完整 .ts 文本。 */
export function tableToTypes(table: Table, source = ""): string {
    return [
        "/**",
        " * 由导表工具自动生成，不要手改。",
        source ? ` * 来源：${source}` : "",
        " */",
        "",
        tableToInterface(table),
        tableToContainer(table),
        "",
    ]
        .filter((line) => line !== undefined)
        .join("\n");
}

/** 生成整个 TableSet 的类型汇总文本。 */
export function generateTypes(tableSet: TableSet): string {
    const tables = [...tableSet.tables].sort((a, b) => a.name.localeCompare(b.name));
    return [
        "/**",
        " * 由导表工具自动生成，不要手改。",
        ` * 来源：${tableSet.source}`,
        ` * 版本：${tableSet.version}`,
        " */",
        "",
        ...tables.flatMap((t) => [tableToInterface(t), tableToContainer(t), ""]),
    ].join("\n");
}

// ---------- CSV ----------

function cell(value: unknown): string {
    if (value === null || value === undefined) return "";
    if (typeof value === "number") {
        if (Number.isInteger(value)) return String(value);
        return value.toFixed(6).replace(/\.?0+$/, "");
    }
    if (typeof value === "boolean") return value ? "true" : "false";
    if (Array.isArray(value)) return value.map((v) => cell(v)).join("|");
    if (typeof value === "object") return JSON.stringify(value);
    return String(value).replace(/\r\n/g, "\\n").replace(/\n/g, "\\n");
}

function quote(text: string): string {
    if (/[",]/.test(text) || text !== text.trim()) {
        return `"${text.replace(/"/g, '""')}"`;
    }
    return text;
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

/** 一张表转 csv 文本。 */
export function tableToCsv(table: Table): string {
    const fields = table.fields.filter((f) => f.exported);
    const names = fields.map((f) => f.name);
    const header = names.map((n) => quote(n)).join(",");

    const rows = [...table.rows];
    if (table.mode !== "single" && names.includes("id")) {
        rows.sort((a, b) => String(a["id"] ?? "").localeCompare(String(b["id"] ?? "")));
    }

    const lines = [header];
    for (const row of rows) {
        lines.push(names.map((name) => quote(cell(getPath(row, name)))).join(","));
    }
    return lines.join("\n") + "\n";
}
