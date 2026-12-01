/**
 * TableSet → TypeScript 类型定义。
 *
 * 生成同名 interface，字段名与 JSON 完全一致（不下划线转驼峰）。
 * 转换会让「Excel 里写的」和「代码里用的」对不上，排查时要在两套命名间来回映射。
 */
import { mkdir, writeFile } from "node:fs/promises";
import { dirname, join } from "node:path";

import type { Field, Table, TableSet, TypeSpec } from "../schema/types.js";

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
            // 具名结构由引用表生成同名 interface，这里直接用名字。
            return spec.namedType ?? "Record<string, unknown>";
        default:
            return "string";
    }
}

/** 字段名转成合法的 TS 属性名。带特殊字符时加引号。 */
function propertyName(name: string): string {
    return /^[A-Za-z_$][A-Za-z0-9_$]*$/.test(name) ? name : JSON.stringify(name);
}

/** 由点号路径构造嵌套的属性声明。`pos.x` → `pos: { x: number }`。 */
interface NestedNode {
    type: TypeSpec | null;
    children: Map<string, NestedNode>;
    comment?: string;
    isArray?: boolean;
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

/** 生成一张表的 interface。 */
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

/** 生成一张表对应的容器类型：list 是数组，map 是 Record，single 是对象。 */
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

/** 生成整个 TableSet 的 .d.ts 内容。 */
export function generateTypes(tableSet: TableSet): string {
    const tables = [...tableSet.tables].sort((a, b) => a.name.localeCompare(b.name));
    const blocks: string[] = [
        "/**",
        " * 由导表工具自动生成，不要手改。",
        ` * 来源：${tableSet.source}`,
        ` * 版本：${tableSet.version}`,
        " */",
        "",
    ];
    for (const table of tables) {
        blocks.push(tableToInterface(table));
        blocks.push(tableToContainer(table));
        blocks.push("");
    }
    return blocks.join("\n");
}

/** 每张表写一个 .ts 文件。 */
export async function writeTypes(tableSet: TableSet, dir: string): Promise<string[]> {
    const written: string[] = [];
    await mkdir(dir, { recursive: true });
    for (const table of tableSet.tables) {
        const blocks = [
            "/**",
            " * 由导表工具自动生成，不要手改。",
            ` * 来源：${tableSet.source} / ${table.sheet}`,
            " */",
            "",
            tableToInterface(table),
            tableToContainer(table),
            "",
        ];
        const path = join(dir, `${table.name}.ts`);
        await writeFile(path, blocks.join("\n"), "utf8");
        written.push(path);
    }
    return written;
}

/** 写一个汇总的 index.ts，方便一次 import。 */
export async function writeIndex(tableSet: TableSet, dir: string): Promise<string> {
    const tables = [...tableSet.tables].sort((a, b) => a.name.localeCompare(b.name));
    const lines = [
        "/** 由导表工具自动生成，不要手改。 */",
        ...tables.map(
            (t) => `export type { ${t.name}, ${t.name}Config } from "./${t.name}.js";`,
        ),
        "",
    ];
    const path = join(dir, "index.ts");
    await writeFile(path, lines.join("\n"), "utf8");
    return path;
}

/** 生成到指定目录。 */
export async function emitTypes(tableSet: TableSet, dir: string): Promise<string[]> {
    await mkdir(dirname(dir), { recursive: true });
    const files = await writeTypes(tableSet, dir);
    files.push(await writeIndex(tableSet, dir));
    return files;
}
