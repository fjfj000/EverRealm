/**
 * 配置加载器。
 *
 * 从 assets/resources/config/ 读导表产物。产物按模块分目录：
 *   config/actor/Action.json
 *   config/country/Building.json
 *   config/npc/NobleRoster.json
 *
 * 用法：
 *   await Config.load("country", "Building");
 *   const rows = Config.table<Building>("country", "Building");
 *
 * 加载过的表缓存在内存，重复调用不重复读盘。
 * 加载失败抛出明确错误，不静默返回空数组——配置缺失应该立刻暴露。
 */
import { JsonAsset, resources } from "cc";

/** 一张表的形态。导表工具按 mode 决定，这里统一按数组处理常见情况。 */
export interface ConfigTable<T> {
    rows: T[];
    /** 来源路径，排查时用。 */
    path: string;
}

/** 加载状态。 */
type CacheEntry = { value: unknown; path: string };

const cache = new Map<string, CacheEntry>();

/** 缓存键：模块 + 表名。 */
function keyOf(module: string, name: string): string {
    return `${module}/${name}`;
}

/** 资源路径。Cocos 的 resources.load 不带扩展名。 */
function pathOf(module: string, name: string): string {
    return module ? `config/${module}/${name}` : `config/${name}`;
}

/**
 * 加载一张表。
 *
 * 产物里表的形态可能是数组（list）、对象（single）或字典（map），
 * 这里都返回原始 JSON，由调用方按 `table` 取值。
 */
export async function load(module: string, name: string): Promise<unknown> {
    const key = keyOf(module, name);
    const cached = cache.get(key);
    if (cached) return cached.value;

    const path = pathOf(module, name);
    const asset = await new Promise<JsonAsset>((resolve, reject) => {
        resources.load(path, JsonAsset, (error, result) => {
            if (error) {
                reject(new Error(`读取配置失败 ${path}：${error.message}`));
                return;
            }
            resolve(result as JsonAsset);
        });
    });

    const value = asset.json;
    if (value === null || value === undefined) {
        throw new Error(`配置 ${path} 内容为空`);
    }
    cache.set(key, { value, path });
    return value;
}

/**
 * 加载并断言是数组。
 *
 * 大多数表是 list 模式（一行一条记录），用这个最省事。
 * 表名不存在或不是数组时抛错，避免把 undefined 当空数组用。
 */
export async function loadTable<T>(module: string, name: string): Promise<T[]> {
    const value = await load(module, name);
    if (!Array.isArray(value)) {
        throw new Error(`配置 ${pathOf(module, name)} 不是数组，请改用 load()`);
    }
    return value as T[];
}

/**
 * 加载字典形态的表（map 模式）。
 *
 * 产物是 `{ 键: 记录 }`，如按 id 索引的配置。
 */
export async function loadMap<T>(module: string, name: string): Promise<Record<string, T>> {
    const value = await load(module, name);
    if (Array.isArray(value)) {
        throw new Error(`配置 ${pathOf(module, name)} 是数组，请改用 loadTable()`);
    }
    return value as Record<string, T>;
}

/** 同步读已加载的表。没加载过返回 undefined，不触发加载。 */
export function cached<T>(module: string, name: string): T | undefined {
    return cache.get(keyOf(module, name))?.value as T | undefined;
}

/** 清空缓存。切场景或测试时用。 */
export function clearCache(): void {
    cache.clear();
}

/** 已加载的表清单，排查时用。 */
export function loaded(): Array<{ module: string; name: string; path: string }> {
    return [...cache.entries()].map(([key, entry]) => {
        const [module = "", name = ""] = key.split("/");
        return { module, name, path: entry.path };
    });
}

/**
 * 模块级批量加载。
 *
 * 一次把某个模块的所有表读进来，启动时用。
 * 任何一张失败都抛错，不做部分成功。
 */
export async function loadModule(module: string, names: string[]): Promise<void> {
    await Promise.all(names.map((name) => load(module, name)));
}
