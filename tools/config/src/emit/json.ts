/**
 * TableSet → 运行时 JSON 文件。
 *
 * 序列化逻辑在 serialize.ts，这里只负责落盘。
 * 不要在这里重写 tableToValue：两份实现会漂移，
 * 之前就因为重复实现导致 kv 模式不生效。
 */
import { mkdir, writeFile } from "node:fs/promises";
import { dirname, join } from "node:path";

import { serialize, tableToValue } from "./serialize.js";
import type { TableSet } from "../schema/types.js";

/** 写出一个 JSON 文件。整个 TableSet 合成一个文件。 */
export async function writeJson(tableSet: TableSet, path: string): Promise<string> {
    const text = serialize(tableSet);
    await mkdir(dirname(path), { recursive: true });
    await writeFile(path, text, "utf8");
    return path;
}

/** 每张表写一个文件。目录由调用方决定。 */
export async function writeJsonPerTable(tableSet: TableSet, dir: string): Promise<string[]> {
    const written: string[] = [];
    await mkdir(dir, { recursive: true });
    for (const table of tableSet.tables) {
        const single: TableSet = { ...tableSet, tables: [table] };
        written.push(await writeJson(single, join(dir, `${table.name}.json`)));
    }
    return written;
}

export { tableToValue };
