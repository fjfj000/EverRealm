/**
 * 采纳清单：决定哪些表最终进运行时。
 *
 * 各模块自己管自己的 xlsx（人工配置或生成器产出），
 * 导表工具只负责「按清单采纳 → 校验 → 导出」。
 *
 * 清单在 tools/config/config/adopt.json。
 */
import { readFileSync, existsSync } from "node:fs";
import { resolve } from "node:path";

/** 一条采纳记录。 */
export interface AdoptEntry {
    module: string;
    /** xlsx 路径，相对项目根。 */
    source: string;
    /** 要采纳的 sheet。空数组表示全部数据 sheet。 */
    tables: string[];
    /** 运行时产物子目录。空表示根目录。 */
    output: string;
    note: string;
}

/** 待办：存在但暂未采纳的表。 */
export interface PendingEntry {
    module: string;
    source: string;
    reason: string;
}

export interface AdoptPlan {
    adopted: AdoptEntry[];
    pending: PendingEntry[];
}

let cache: AdoptPlan | null = null;

/** 读采纳清单。文件不存在时返回空清单。 */
export function loadAdoptPlan(root = process.cwd()): AdoptPlan {
    if (cache) return cache;
    const candidates = [
        resolve(root, "tools/config/config/adopt.json"),
        resolve(root, "config/adopt.json"),
    ];
    for (const path of candidates) {
        if (!existsSync(path)) continue;
        try {
            const parsed = JSON.parse(readFileSync(path, "utf8")) as Record<string, unknown>;
            const adopted = Array.isArray(parsed["adopted"])
                ? (parsed["adopted"] as Array<Record<string, unknown>>).map(toEntry)
                : [];
            const pending = Array.isArray(parsed["pending"])
                ? (parsed["pending"] as Array<Record<string, unknown>>).map(toPending)
                : [];
            cache = { adopted, pending };
            return cache;
        } catch {
            // 解析失败视为空清单，由调用方报错。
        }
    }
    cache = { adopted: [], pending: [] };
    return cache;
}

function toEntry(raw: Record<string, unknown>): AdoptEntry {
    return {
        module: String(raw["module"] ?? ""),
        source: String(raw["source"] ?? ""),
        tables: Array.isArray(raw["tables"]) ? (raw["tables"] as string[]).map(String) : [],
        output: String(raw["output"] ?? ""),
        note: String(raw["note"] ?? ""),
    };
}

function toPending(raw: Record<string, unknown>): PendingEntry {
    return {
        module: String(raw["module"] ?? ""),
        source: String(raw["source"] ?? ""),
        reason: String(raw["reason"] ?? ""),
    };
}

/** 清缓存。测试用。 */
export function resetAdoptCache(): void {
    cache = null;
}
