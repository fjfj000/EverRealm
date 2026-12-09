/**
 * 导表命令行。
 *
 *   export   读 xlsx，导出运行时 JSON + TS 类型 + csv 镜像
 *   migrate  把旧 JSON 转成规范 xlsx（一期迁移用）
 *
 * 退出码：0 干净，1 有警告（数据问题），2 有错误或参数错误。
 */
import { existsSync } from "node:fs";
import { dirname, join, relative, resolve } from "node:path";

import { readWorkbook } from "./adapters/excel.js";
import { writeJsonPerTable } from "./emit/json.js";
import { emitTypes } from "./emit/typescript.js";
import { writeCsvMirror } from "./emit/csv-mirror.js";
import { validate } from "./validate/validators.js";
import { writeReport } from "./report/report.js";
import type { ExportResult, Issue } from "./schema/types.js";
import { runGenerator, toOverrides, summarizeDiffs, generatorPaths } from "./generator/framework.js";
import { loadAdoptPlan } from "./adopt.js";
import { ensureMetas, ensureDirMeta } from "./emit/cocos-meta.js";

interface Paths {
    root: string;
    config: string;
    runtime: string;
    types: string;
    mirror: string;
    report: string;
}

/** 从起点向上找带 package.json 且含 creator 字段的目录（Cocos 工程根）。 */
async function findProjectRoot(start: string): Promise<string> {
    const { readFile: read } = await import("node:fs/promises");
    let dir = resolve(start);
    for (let i = 0; i < 8; i += 1) {
        try {
            const text = await read(join(dir, "package.json"), "utf8");
            const pkg = JSON.parse(text) as Record<string, unknown>;
            // Cocos 工程的 package.json 有 creator 字段，区别于工具目录的。
            if ("creator" in pkg) return dir;
        } catch {
            // 没有就继续往上找。
        }
        const parent = dirname(dir);
        if (parent === dir) break;
        dir = parent;
    }
    // 找不到就用上两级兜底。
    return resolve(start, "../..");
}

/** 从项目根推各个目录。 */
function pathsOf(root: string): Paths {
    return {
        root,
        config: join(root, "config"),
        runtime: join(root, "assets/resources/config"),
        types: join(root, "tools/config/generated"),
        mirror: join(root, "config/mirror"),
        report: join(root, "tools/config/report"),
    };
}

function usage(): void {
    console.log(`用法：
  node dist/cli.js export --input config/Region.xlsx [--name Region]
  node dist/cli.js export --all
  node dist/cli.js migrate --input docs/xxx.json --output config/Xxx.xlsx

选项：
  --input   输入文件
  --output  输出路径
  --name    表名（默认取文件名）
  --all     扫描 config/ 下所有 xlsx
  --dry-run 只检查，不写文件
  --clean   导出前清空目标目录的旧产物

  node dist/src/cli.js gen --name Roster --data <生成器输出.json> --module region [--mode merge|generate|diff]
`);
}

/** 清空目录里的 .json / .ts / .csv，避免旧表名残留。 */
async function cleanOutput(dir: string, extensions: string[]): Promise<number> {
    const { readdir, unlink } = await import("node:fs/promises");
    let removed = 0;
    try {
        for (const name of await readdir(dir)) {
            if (extensions.some((ext) => name.endsWith(ext))) {
                await unlink(join(dir, name));
                removed += 1;
            }
        }
    } catch {
        // 目录不存在，不用清。
    }
    return removed;
}

async function exportOne(
    input: string,
    name: string | null,
    paths: Paths,
    dryRun: boolean,
    clean: boolean,
    force: boolean,
): Promise<number> {
    const started = Date.now();
    const timing: Record<string, number> = {};

    const t0 = Date.now();
    const { tableSet, issues: readIssues, skipped } = await readWorkbook(input, { version: 1 });
    timing["读取"] = Date.now() - t0;
    timing["tables"] = tableSet.tables.length;
    timing["version"] = tableSet.version;

    if (name) {
        for (const table of tableSet.tables) table.name = name;
    }

    // 校验：单字段 + 跨表引用 + 唯一性。
    const t1 = Date.now();
    const checked = validate(tableSet);
    timing["校验"] = Date.now() - t1;
    const issues: Issue[] = [...readIssues, ...checked.issues];

    const errors = issues.filter((i) => i.level === "error");
    const warnings = issues.filter((i) => i.level === "warning");

    console.log(`读入 ${input}`);
    console.log(`  表 ${tableSet.tables.length} 张，跳过 ${skipped.length} 个 sheet`);
    for (const item of skipped) {
        console.log(`    跳过 ${item.sheet}：${item.reason}`);
    }
    for (const table of tableSet.tables) {
        const exported = table.fields.filter((f) => f.exported).length;
        console.log(`    ${table.name}（${table.mode}）${table.rows.length} 行，${exported} 个导出字段`);
    }

    if (warnings.length) {
        console.log(`  警告 ${warnings.length} 条：`);
        for (const w of warnings.slice(0, 8)) {
            const where = `[${w.table}]${w.rowIndex ? ` 行${w.rowIndex}` : ""}${w.field ? ` ${w.field}` : ""}`;
            console.log(`    ${where} ${w.message}`);
        }
        if (warnings.length > 8) console.log(`    …… 另有 ${warnings.length - 8} 条`);
    }
    if (errors.length) {
        console.log(`  错误 ${errors.length} 条：`);
        for (const e of errors.slice(0, 12)) {
            const where = `[${e.table}]${e.rowIndex ? ` 行${e.rowIndex}` : ""}${e.field ? ` ${e.field}` : ""}`;
            console.log(`    ${where} ${e.message}`);
        }
        if (errors.length > 12) console.log(`    …… 另有 ${errors.length - 12} 条`);
    }

    const blocked = checked.blocked && !force;
    if (blocked && !dryRun) {
        console.log("  有阻塞级错误，未写文件。加 --force 可强制导出。");
        await writeReport(
            {
                result: { outputs: [], skipped, issues, timing },
                input,
                artifacts: [],
            },
            paths.report,
        );
        // 有阻塞级错误：返回 2，区别于「只有警告」的 1。
        return 2;
    }

    if (dryRun) {
        console.log(`  dry-run，未写文件。耗时 ${Date.now() - started}ms`);
        return 0;
    }

    if (clean) {
        const a = await cleanOutput(paths.runtime, [".json"]);
        const b = await cleanOutput(paths.types, [".ts"]);
        const c = await cleanOutput(paths.mirror, [".csv"]);
        console.log(`  清理旧产物：JSON ${a}、类型 ${b}、镜像 ${c}`);
    }

    const t2 = Date.now();
    const json = await writeJsonPerTable(tableSet, paths.runtime);
    const types = await emitTypes(tableSet, paths.types);
    const mirror = await writeCsvMirror(tableSet, paths.mirror);
    const meta = await ensureMetas(paths.runtime, json);
    timing["写出"] = Date.now() - t2;

    console.log(`  写出 JSON ${json.length} 个 → ${paths.runtime}`);
    console.log(`  写出类型 ${types.length} 个 → ${paths.types}`);
    console.log(`  写出镜像 ${mirror.length} 个 → ${paths.mirror}`);
    if (meta.created > 0) console.log(`  补写 meta ${meta.created} 个`);

    // 统计产物大小。
    const { stat } = await import("node:fs/promises");
    const artifacts: Array<{ path: string; bytes: number }> = [];
    for (const file of [...json, ...types, ...mirror]) {
        try {
            const info = await stat(file);
            artifacts.push({ path: relative(paths.root, file), bytes: info.size });
        } catch {
            // 文件刚写就该存在，读不到就跳过。
        }
    }

    const result: ExportResult = { outputs: [...json, ...types, ...mirror], skipped, issues, timing };
    const report = await writeReport({ result, input, artifacts }, paths.report);
    console.log(`  报告 → ${report}`);
    console.log(`  耗时 ${Date.now() - started}ms`);

    // 退出码约定：0 干净，1 有警告（数据问题，不阻塞），2 有错误。
    // CI 可以据此区分「能过」「要看看」「必须修」。
    if (errors.length > 0) return 2;
    if (warnings.length > 0) return 1;
    return 0;
}

/**
 * 按 adopt.json 批量导出。
 *
 * 每个模块自己管自己的 xlsx；这里只做采纳：读表 → 校验 → 写产物。
 * 一个模块失败不影响其他模块，最后汇总退出码。
 */
async function exportAll(
    paths: Paths,
    dryRun: boolean,
    clean: boolean,
    force: boolean,
): Promise<number> {
    const plan = loadAdoptPlan(paths.root);
    if (plan.adopted.length === 0) {
        console.error("采纳清单为空。检查 tools/config/config/adopt.json");
        return 2;
    }

    console.log(`采纳清单：${plan.adopted.length} 个来源`);
    if (plan.pending.length > 0) {
        console.log(`  另有 ${plan.pending.length} 个待办（未采纳）：`);
        for (const item of plan.pending) {
            console.log(`    ${item.module}：${item.reason}`);
        }
    }
    console.log();

    if (clean && !dryRun) {
        const a = await cleanOutput(paths.runtime, [".json"]);
        const b = await cleanOutput(paths.types, [".ts"]);
        const c = await cleanOutput(paths.mirror, [".csv"]);
        console.log(`清理旧产物：JSON ${a}、类型 ${b}、镜像 ${c}\n`);
    }

    let worst = 0;
    let totalTables = 0;
    let totalErrors = 0;
    let totalWarnings = 0;

    for (const entry of plan.adopted) {
        const sourcePath = resolve(paths.root, entry.source);
        if (!existsSync(sourcePath)) {
            console.log(`✗ ${entry.module}`);
            console.log(`  找不到 ${entry.source}`);
            worst = Math.max(worst, 2);
            continue;
        }

        const result = await readWorkbook(sourcePath, { version: 1 });
        let tables = result.tableSet.tables;

        // 只保留清单里点名的 sheet。空数组表示全要。
        if (entry.tables.length > 0) {
            const wanted = new Set(entry.tables);
            tables = tables.filter((t) => wanted.has(t.sheet) || wanted.has(t.name));
            const missing = entry.tables.filter(
                (name) => !tables.some((t) => t.sheet === name || t.name === name),
            );
            if (missing.length > 0) {
                console.log(`  警告：清单里的 sheet 未找到：${missing.join("、")}`);
            }
        }

        const tableSet = { ...result.tableSet, tables };
        const checked = validate(tableSet);
        const issues = [...result.issues, ...checked.issues];
        const errors = issues.filter((i) => i.level === "error");
        const warnings = issues.filter((i) => i.level === "warning");
        totalTables += tables.length;
        totalErrors += errors.length;
        totalWarnings += warnings.length;

        const mark = errors.length > 0 ? "✗" : warnings.length > 0 ? "!" : "✓";
        console.log(`${mark} ${entry.module}  ${tables.length} 表 ${tables.reduce((s, t) => s + t.rows.length, 0)} 行`);
        if (entry.note) console.log(`    ${entry.note}`);
        for (const table of tables) {
            console.log(`    ${table.name}（${table.mode}）${table.rows.length} 行`);
        }
        for (const issue of issues.slice(0, 5)) {
            const where = `${issue.table ?? ""}${issue.rowIndex ? ` 行${issue.rowIndex}` : ""}${issue.field ? ` ${issue.field}` : ""}`;
            console.log(`    [${issue.level}] ${where} ${issue.message}`);
        }
        if (issues.length > 5) console.log(`    …… 另有 ${issues.length - 5} 条`);

        if (errors.length > 0) {
            worst = Math.max(worst, 2);
            if (!force) {
                console.log("    有错误，跳过导出\n");
                continue;
            }
        } else if (warnings.length > 0) {
            worst = Math.max(worst, 1);
        }

        if (dryRun) {
            console.log("    dry-run\n");
            continue;
        }

        // 产物按模块分目录。
        const runtimeDir = entry.output
            ? join(paths.runtime, entry.output)
            : paths.runtime;
        const typeDir = entry.output
            ? join(paths.types, entry.output)
            : paths.types;
        const mirrorDir = entry.output
            ? join(paths.mirror, entry.output)
            : paths.mirror;

        const json = await writeJsonPerTable(tableSet, runtimeDir);
        const types = await emitTypes(tableSet, typeDir);
        const mirror = await writeCsvMirror(tableSet, mirrorDir);
        // resources 下的 json 与目录都需要 .meta，否则 Cocos 编辑器会自己补一遍。
        await ensureDirMeta(runtimeDir);
        const meta = await ensureMetas(runtimeDir, json);
        const metaNote = meta.created > 0 ? `、meta ${meta.created}` : "";
        console.log(`    写出 JSON ${json.length}、类型 ${types.length}、镜像 ${mirror.length}${metaNote}\n`);
    }

    // 汇总报告。
    const artifacts: Array<{ path: string; bytes: number }> = [];
    const result: ExportResult = {
        outputs: [],
        skipped: [],
        issues: [],
        timing: { tables: totalTables },
    };
    const report = await writeReport(
        { result, input: "adopt.json（批量）", artifacts },
        paths.report,
    );

    console.log(`合计：${plan.adopted.length} 个模块，${totalTables} 张表`);
    if (totalErrors > 0) console.log(`  错误 ${totalErrors} 条`);
    if (totalWarnings > 0) console.log(`  警告 ${totalWarnings} 条`);
    if (!dryRun) console.log(`  报告 → ${report}`);
    return worst;
}

async function main(): Promise<number> {
    const args = process.argv.slice(2);
    if (args.length === 0) {
        usage();
        return 2;
    }
    const command = args[0];
    const options = new Map<string, string>();
    for (let i = 1; i < args.length; i += 1) {
        const arg = args[i] ?? "";
        if (arg.startsWith("--")) {
            const next = args[i + 1];
            const value = next !== undefined && !next.startsWith("--") ? next : "";
            if (value) i += 1;
            options.set(arg.slice(2), value);
        }
    }
    const rootArg = options.get("root");
    const projectRoot = rootArg ? resolve(rootArg) : await findProjectRoot(process.cwd());
    const paths = pathsOf(projectRoot);
    const dryRun = options.has("dry-run");

    if (command === "export") {
        // --all 走采纳清单批量导出，不需要 --input。
        if (options.has("all")) {
            return exportAll(paths, dryRun, options.has("clean"), options.has("force"));
        }
        const input = options.get("input");
        if (!input) {
            console.error("缺少 --input（或改用 --all 按采纳清单批量导出）");
            return 2;
        }
        return exportOne(
            resolve(input),
            options.get("name") ?? null,
            paths,
            dryRun,
            options.has("clean"),
            options.has("force"),
        );
    }

    // 按采纳清单批量导出。
    if (command === "export" && options.has("all")) {
        return exportAll(paths, dryRun, options.has("clean"), options.has("force"));
    }

    if (command === "gen") {
        const name = options.get("name");
        const mode = (options.get("mode") ?? "merge") as "generate" | "merge" | "diff";
        const dataPath = options.get("data");
        if (!name || !dataPath) {
            console.error("gen 需要 --name 与 --data（生成器输出的 JSON）。--module 指定产物子目录，如 region。");
            return 2;
        }
        const { readFile: read } = await import("node:fs/promises");
        const payload = JSON.parse(await read(resolve(dataPath), "utf8")) as Record<string, unknown>;
        const generated = payload["roster"] ?? payload["rows"] ?? [];
        if (!Array.isArray(generated)) {
            console.error("生成数据里没有 roster / rows 数组");
            return 2;
        }
        const moduleArg = options.get("module") ?? "";
        const pathsGen = generatorPaths(paths.root, name, moduleArg);

        // 读覆盖表（若存在）。覆盖表是普通的 list xlsx。
        let overrides: ReturnType<typeof toOverrides> = [];
        if (existsSync(pathsGen.override)) {
            const { tableSet } = await readWorkbook(pathsGen.override);
            const first = tableSet.tables[0];
            if (first) overrides = toOverrides(first.rows);
            console.log(`覆盖表 ${relative(paths.root, pathsGen.override)}：${overrides.length} 条`);
        }

        const summary = await runGenerator({
            name,
            mode,
            generated: generated as Array<Record<string, unknown>>,
            overrides,
            generatedPath: pathsGen.generated,
            runtimePath: pathsGen.runtime,
            write: !dryRun,
        });

        console.log(`生成器 ${name}，模式 ${mode}`);
        console.log(`  共 ${summary.total} 条，应用覆盖 ${summary.applied} 条`);
        if (summary.missing.length) {
            console.log(`  覆盖了不存在的 id：${summary.missing.join("、")}`);
        }
        if (summary.badFields.length) {
            console.log(`  覆盖了不存在的字段：${summary.badFields.join("、")}`);
        }
        const d = summarizeDiffs(summary.diffs);
        console.log(`  与现有产物比对：新增 ${d.added}、修改 ${d.changed}、删除 ${d.removed}`);
        for (const line of d.sample) console.log(`    ${line}`);
        for (const file of summary.written) {
            console.log(`  写出 ${relative(paths.root, file)}`);
        }
        const errors = summary.issues.filter((i) => i.level === "error");
        return errors.length ? 1 : 0;
    }

    if (command === "migrate") {
        const input = options.get("input");
        const output = options.get("output");
        if (!input || !output) {
            console.error("migrate 需要 --input 与 --output");
            return 2;
        }
        const { migrateJsonToXlsx } = await import("./migrate.js");
        await migrateJsonToXlsx(resolve(input), resolve(output));
        console.log(`已写出 ${output}`);
        return 0;
    }

    usage();
    return 2;
}

main()
    .then((code) => process.exit(code))
    .catch((error: unknown) => {
        console.error("导出失败：", error instanceof Error ? error.message : error);
        process.exit(1);
    });
