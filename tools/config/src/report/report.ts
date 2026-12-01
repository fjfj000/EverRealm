/**
 * 导出报告。
 *
 * 每次导出写一份 latest.html 与带时间戳的历史。报告包含：
 *   - 汇总（表数、跳过、错误、警告）
 *   - 跳过清单（证明工具认识那些 sheet，不是漏了）
 *   - 问题明细（表/行/列/描述）
 *   - 产物清单
 *   - 各阶段耗时
 *
 * 报告本身不进 git，但保留最近 N 份便于排查。
 */
import { mkdir, writeFile } from "node:fs/promises";
import { join } from "node:path";

import type { ExportResult, Issue } from "../schema/types.js";

const KEEP_HISTORY = 20;

export interface ReportData {
    result: ExportResult;
    /** 输入文件路径。 */
    input: string;
    /** 产物列表，含大小。 */
    artifacts: Array<{ path: string; bytes: number }>;
}

/** 生成报告 HTML。 */
export function renderHtml(data: ReportData): string {
    const { result, input, artifacts } = data;
    const errors = result.issues.filter((i) => i.level === "error");
    const warnings = result.issues.filter((i) => i.level === "warning");
    const infos = result.issues.filter((i) => i.level === "info");
    const now = new Date();

    return `<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>导表报告 · ${escapeHtml(input)}</title>
<style>
  :root { --ink:#1f2a36; --title:#28333e; --accent:#b3402a; --ok:#3f6b52; --line:#c7d0d8; --alt:#f4f6f8; }
  * { box-sizing: border-box; }
  body { margin:0; padding:24px; font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;
         color:var(--ink); background:#fbfcfd; font-size:13px; }
  h1 { font-size:17px; margin:0 0 4px; }
  .meta { color:#6b7c8c; font-size:12px; margin-bottom:18px; }
  .cards { display:flex; gap:10px; margin-bottom:18px; flex-wrap:wrap; }
  .card { background:#fff; border:1px solid var(--line); border-radius:6px; padding:10px 16px; min-width:100px; }
  .card .n { font-size:22px; font-weight:600; }
  .card .l { font-size:11px; color:#6b7c8c; margin-top:2px; }
  .card.err .n { color:var(--accent); }
  .card.ok .n { color:var(--ok); }
  section { background:#fff; border:1px solid var(--line); border-radius:6px; margin-bottom:14px; overflow:hidden; }
  section > h2 { margin:0; padding:9px 14px; font-size:13px; background:var(--alt);
                 border-bottom:1px solid var(--line); font-weight:600; }
  table { width:100%; border-collapse:collapse; }
  th, td { padding:6px 10px; text-align:left; border-bottom:1px solid #eef2f5; vertical-align:top; }
  th { font-size:11px; color:#6b7c8c; font-weight:600; background:#fafcfe; }
  tr:last-child td { border-bottom:0; }
  td.num { text-align:right; font-variant-numeric:tabular-nums; }
  .tag { display:inline-block; padding:1px 7px; border-radius:9px; font-size:11px; }
  .tag.error { background:#fbeae6; color:var(--accent); }
  .tag.warning { background:#fdf4e3; color:#8a6d1f; }
  .tag.info { background:#eef4f8; color:#3c6178; }
  .empty { padding:16px 14px; color:#7b8a97; }
  code { font-family:ui-monospace,Menlo,monospace; font-size:12px; background:#f0f3f6; padding:0 4px; border-radius:3px; }
  .path { color:#6b7c8c; font-size:12px; }
</style>
</head>
<body>
<h1>导表报告</h1>
<div class="meta">
  输入：<code>${escapeHtml(input)}</code> ·
  生成时间：${now.toLocaleString("zh-CN")} ·
  版本：${result.timing["version"] ?? 1}
</div>

<div class="cards">
  <div class="card ok"><div class="n">${countTables(result)}</div><div class="l">导出的表</div></div>
  <div class="card"><div class="n">${result.skipped.length}</div><div class="l">跳过的 sheet</div></div>
  <div class="card err"><div class="n">${errors.length}</div><div class="l">错误</div></div>
  <div class="card"><div class="n">${warnings.length}</div><div class="l">警告</div></div>
  <div class="card"><div class="n">${artifacts.length}</div><div class="l">产物文件</div></div>
</div>

${renderSkipped(result.skipped)}
${renderIssues("错误", errors, "error")}
${renderIssues("警告", warnings, "warning")}
${infos.length ? renderIssues("提示", infos, "info") : ""}
${renderArtifacts(artifacts)}
${renderTiming(result.timing)}

</body></html>`;
}

function countTables(result: ExportResult): number {
    // timing 里存了表数，避免为此再传参。
    return Number(result.timing["tables"] ?? 0);
}

function renderSkipped(skipped: Array<{ sheet: string; reason: string }>): string {
    if (skipped.length === 0) return "";
    const rows = skipped
        .map(
            (s) => `<tr><td><code>${escapeHtml(s.sheet)}</code></td><td>${escapeHtml(s.reason)}</td></tr>`,
        )
        .join("\n");
    return `<section>
<h2>跳过的 sheet（${skipped.length}）</h2>
<table><thead><tr><th style="width:220px">sheet</th><th>原因</th></tr></thead>
<tbody>${rows}</tbody></table>
</section>`;
}

function renderIssues(title: string, issues: Issue[], kind: string): string {
    if (issues.length === 0) {
        return `<section><h2>${title}（0）</h2><div class="empty">没有${title}。</div></section>`;
    }
    const rows = issues
        .map(
            (i) => `<tr>
  <td><span class="tag ${kind}">${kind}</span></td>
  <td><code>${escapeHtml(i.table ?? "")}</code></td>
  <td class="num">${i.rowIndex ?? ""}</td>
  <td><code>${escapeHtml(i.field ?? "")}</code></td>
  <td>${escapeHtml(i.message)}</td>
</tr>`,
        )
        .join("\n");
    return `<section>
<h2>${title}（${issues.length}）</h2>
<table><thead><tr>
  <th style="width:64px">级别</th><th style="width:160px">表</th>
  <th style="width:56px">行</th><th style="width:160px">字段</th><th>说明</th>
</tr></thead>
<tbody>${rows}</tbody></table>
</section>`;
}

function renderArtifacts(artifacts: Array<{ path: string; bytes: number }>): string {
    if (artifacts.length === 0) return "";
    const rows = artifacts
        .map(
            (a) => `<tr><td class="path"><code>${escapeHtml(a.path)}</code></td>
  <td class="num">${formatBytes(a.bytes)}</td></tr>`,
        )
        .join("\n");
    return `<section>
<h2>产物（${artifacts.length}）</h2>
<table><thead><tr><th>路径</th><th style="width:100px">大小</th></tr></thead>
<tbody>${rows}</tbody></table>
</section>`;
}

function renderTiming(timing: Record<string, number>): string {
    const entries = Object.entries(timing).filter(([k]) => k !== "tables" && k !== "version");
    if (entries.length === 0) return "";
    const rows = entries
        .map(([k, v]) => `<tr><td><code>${escapeHtml(k)}</code></td><td class="num">${v} ms</td></tr>`)
        .join("\n");
    return `<section>
<h2>耗时</h2>
<table><thead><tr><th>阶段</th><th style="width:100px">耗时</th></tr></thead>
<tbody>${rows}</tbody></table>
</section>`;
}

function formatBytes(bytes: number): string {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / 1024 / 1024).toFixed(2)} MB`;
}

function escapeHtml(text: string): string {
    return String(text)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
}

/** 写报告到目录。latest.html 始终指向本次；另存一份带时间戳的。 */
export async function writeReport(data: ReportData, dir: string): Promise<string> {
    await mkdir(dir, { recursive: true });
    const html = renderHtml(data);
    const latest = join(dir, "latest.html");
    await writeFile(latest, html, "utf8");
    const stamp = new Date()
        .toISOString()
        .replace(/[:.]/g, "-")
        .replace("T", "_")
        .slice(0, 19);
    await writeFile(join(dir, `report_${stamp}.html`), html, "utf8");
    await prune(dir);
    return latest;
}

/** 只保留最近 N 份历史报告。 */
async function prune(dir: string): Promise<void> {
    const { readdir, unlink } = await import("node:fs/promises");
    try {
        const files = (await readdir(dir))
            .filter((n) => n.startsWith("report_") && n.endsWith(".html"))
            .sort();
        while (files.length > KEEP_HISTORY) {
            const oldest = files.shift();
            if (oldest) await unlink(join(dir, oldest));
        }
    } catch {
        // 清理失败不影响导出。
    }
}
