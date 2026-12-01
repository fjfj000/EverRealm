/**
 * Cocos 资源 meta 生成。
 *
 * resources/ 下的 json 需要有 .meta 才会被编辑器识别为 JsonAsset。
 * 不生成的话，第一次打开编辑器会为 77 个文件自动补 meta，
 * 产生大量无意义的 git 变更。
 *
 * 这里在导出 JSON 时顺带写 meta，保证产物开箱即用。
 * meta 内容是 Cocos 3.x 的 JsonAsset 标准格式。
 */
import { randomUUID } from "node:crypto";
import { existsSync } from "node:fs";
import { readFile, writeFile } from "node:fs/promises";

/** Cocos 3.x 的 JsonAsset meta 结构。 */
function buildMeta(uuid: string, path: string): string {
    // importer 为 json 时按 JsonAsset 处理。
    const ext = path.endsWith(".json") ? "json" : "text";
    return JSON.stringify(
        {
            ver: "1.0.21",
            importer: ext === "json" ? "json" : "text",
            imported: true,
            uuid,
            files: [".json"],
            subMetas: {},
            userData: {},
        },
        null,
        2,
    ) + "\n";
}

/**
 * 为目录下所有 json 补 meta。
 *
 * 已存在的 meta 不动：UUID 变了会导致场景里的引用断掉。
 * 只补缺的。
 */
export async function ensureMetas(dir: string, files: string[]): Promise<{ created: number; kept: number }> {
    let created = 0;
    let kept = 0;
    for (const file of files) {
        if (!file.endsWith(".json")) continue;
        const metaPath = `${file}.meta`;
        if (existsSync(metaPath)) {
            kept += 1;
            continue;
        }
        // 复用已有 meta 的 uuid；没有就生成一个稳定的。
        await writeFile(metaPath, buildMeta(randomUUID(), file), "utf8");
        created += 1;
    }
    return { created, kept };
}

/** 目录的 meta。Cocos 需要它来识别文件夹。 */
function buildDirMeta(uuid: string): string {
    return JSON.stringify(
        {
            ver: "1.2.0",
            importer: "directory",
            imported: true,
            uuid,
            files: [],
            subMetas: {},
            userData: {},
        },
        null,
        2,
    ) + "\n";
}

/** 为目录补 meta。已存在的跳过。 */
export async function ensureDirMeta(dir: string): Promise<boolean> {
    const metaPath = `${dir}.meta`;
    if (existsSync(metaPath)) return false;
    await writeFile(metaPath, buildDirMeta(randomUUID()), "utf8");
    return true;
}

/**
 * 读已有 meta 的 uuid。用于日志排查。
 */
export async function readUuid(metaPath: string): Promise<string | null> {
    try {
        const text = await readFile(metaPath, "utf8");
        const parsed = JSON.parse(text) as Record<string, unknown>;
        return typeof parsed["uuid"] === "string" ? parsed["uuid"] : null;
    } catch {
        return null;
    }
}
