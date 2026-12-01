/**
 * 导表工作台：浏览器里读 xlsx、编辑、校验、导出。
 *
 * 三种能力：
 *   1. 编辑单元格，改动即时校验、即时反映到导出预览
 *   2. 生成器：按规则批量填数据（如生成 NPC）
 *   3. 导出：下载改好的 xlsx，回到 Excel 继续编辑
 *
 * 页面与命令行共用 src/ 的解析、校验、序列化代码，
 * 所以浏览器里看到的和命令行导出的是同一套结果。
 */
import { readWorkbookBuffer, setMaps } from "../src/adapters/browser-excel.js";
import { validate } from "../src/validate/validators.js";
import { tableToJson, tableToTypes, tableToCsv } from "../src/emit/serialize.js";
import type { Issue, Table, TableSet } from "../src/schema/types.js";

/** 一次编辑记录，用于撤销。 */
interface EditRecord {
    table: string;
    rowIndex: number;
    field: string;
    before: unknown;
    after: unknown;
}

interface State {
    fileName: string;
    tableSet: TableSet | null;
    skipped: Array<{ sheet: string; reason: string }>;
    issues: Issue[];
    currentTable: string | null;
    previewKind: "json" | "types" | "csv";
    /** 编辑历史，支持撤销。 */
    history: EditRecord[];
    /** 已改动的单元格集合，用于显示标记。 */
    dirty: Set<string>;
    /** 搜索关键词。 */
    search: string;
}

const state: State = {
    fileName: "",
    tableSet: null,
    skipped: [],
    issues: [],
    currentTable: null,
    previewKind: "json",
    history: [],
    dirty: new Set(),
    search: "",
};

const MAX_ROWS = 300;

const el = <K extends keyof HTMLElementTagNameMap>(
    tag: K,
    attrs: Record<string, string> = {},
    children: Array<Node | string> = [],
): HTMLElementTagNameMap[K] => {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
        if (k === "text") node.textContent = v;
        else if (k === "class") node.className = v;
        else node.setAttribute(k, v);
    }
    for (const child of children) {
        node.appendChild(typeof child === "string" ? document.createTextNode(child) : child);
    }
    return node;
};

function loadMaps(): void {
    const scope = window as unknown as {
        __SHEET_MAP__?: Record<string, unknown>;
        __FIELD_MAP__?: Record<string, string>;
    };
    setMaps(scope.__SHEET_MAP__ ?? {}, scope.__FIELD_MAP__ ?? {});
}

function summarize(): { tables: number; rows: number; errors: number; warnings: number; edits: number } {
    const tables = state.tableSet?.tables.length ?? 0;
    const rows = state.tableSet?.tables.reduce((sum, t) => sum + t.rows.length, 0) ?? 0;
    return {
        tables,
        rows,
        errors: state.issues.filter((i) => i.level === "error").length,
        warnings: state.issues.filter((i) => i.level === "warning").length,
        edits: state.history.length,
    };
}

// ---------- 编辑 ----------

/** 单元格的键。用于判断是否改过。 */
function cellKey(table: string, row: number, field: string): string {
    return `${table}|${row}|${field}`;
}

/** 把字符串按字段类型解析成值。 */
function parseInput(text: string, table: Table, fieldName: string): unknown {
    const field = table.fields.find((f) => f.name === fieldName);
    if (!field || !field.type) return text;
    const spec = field.type;
    if (spec.isArray) {
        return text
            .split("|")
            .map((s) => s.trim())
            .filter(Boolean)
            .map((s) => (spec.base === "int" || spec.base === "float" ? Number(s) : s));
    }
    switch (spec.base) {
        case "int":
        case "long": {
            const n = Number(text);
            return Number.isFinite(n) ? Math.trunc(n) : text;
        }
        case "float":
        case "double": {
            const n = Number(text);
            return Number.isFinite(n) ? n : text;
        }
        case "bool":
            return ["true", "1", "是", "yes"].includes(text.trim().toLowerCase());
        default:
            return text;
    }
}

/** 值转成输入框里的文本。 */
function toInputText(value: unknown): string {
    if (value === null || value === undefined) return "";
    if (Array.isArray(value)) return value.join("|");
    if (typeof value === "object") return JSON.stringify(value);
    return String(value);
}

/** 改一个单元格。 */
function editCell(table: Table, rowIndex: number, fieldName: string, text: string): void {
    const row = table.rows[rowIndex];
    if (!row) return;
    const before = getPath(row, fieldName);
    const after = parseInput(text, table, fieldName);
    if (JSON.stringify(before) === JSON.stringify(after)) return;

    setPath(row, fieldName.split("."), after);
    state.history.push({ table: table.name, rowIndex, field: fieldName, before, after });
    state.dirty.add(cellKey(table.name, rowIndex, fieldName));
    revalidatePartial();
}

/**
 * 重跑校验并局部刷新。
 *
 * 不调 render()：整页重绘会销毁正在编辑的输入框、丢焦点、
 * 打断输入法组合。只更新受影响的几处。
 */
function revalidatePartial(): void {
    if (!state.tableSet) return;
    state.issues = validate(state.tableSet).issues;

    // 1. 表列表的问题数徽标
    refreshSidebarBadges();
    // 2. 当前表格的单元格高亮
    refreshCellMarks();
    // 3. 顶栏统计
    refreshHeaderStats();
    // 4. 问题列表
    const issuePanel = document.querySelector<HTMLElement>('[data-role="issues"]');
    if (issuePanel) {
        issuePanel.replaceWith(renderIssues());
    }
    // 5. 导出预览（数据变了）
    const preview = document.querySelector<HTMLElement>(".preview");
    if (preview) preview.replaceWith(renderPreview());
    // 6. 撤销按钮
    const toolbar = document.querySelector<HTMLElement>('[data-role="toolbar"]');
    if (toolbar) toolbar.replaceWith(renderToolbar());
}

/** 只更新侧栏里每张表的问题数。 */
function refreshSidebarBadges(): void {
    const buttons = document.querySelectorAll<HTMLElement>(".table-item");
    buttons.forEach((btn) => {
        const nameNode = btn.querySelector(".table-name");
        const name = nameNode?.textContent ?? "";
        const issues = state.issues.filter((i) => i.table === name);
        const hasError = issues.some((i) => i.level === "error");
        const existing = btn.querySelector(".badge");
        if (issues.length === 0) {
            existing?.remove();
            return;
        }
        const badge = existing ?? el("span", { class: "badge" });
        badge.className = `badge${hasError ? " err" : ""}`;
        badge.textContent = String(issues.length);
        if (!existing) btn.appendChild(badge);
    });
}

/** 只更新当前表格里单元格的红黄底。 */
function refreshCellMarks(): void {
    const table = currentTable();
    if (!table) return;
    const issueIndex = new Set<string>();
    for (const issue of state.issues) {
        if (issue.table !== table.name || !issue.field) continue;
        issueIndex.add(`${issue.rowIndex}|${issue.field}`);
    }
    const inputs = document.querySelectorAll<HTMLInputElement>(".cell-input");
    inputs.forEach((input) => {
        const rowIndex = Number(input.dataset.row ?? "-1");
        const field = input.dataset.field ?? "";
        const td = input.parentElement;
        if (!td || !field) return;
        const isDirty = state.dirty.has(cellKey(table.name, rowIndex, field));
        const hasIssue = issueIndex.has(`${rowIndex + 1}|${field}`);
        td.className = ["cell", isDirty ? "dirty" : "", hasIssue ? "has-issue" : ""]
            .filter(Boolean)
            .join(" ");
    });
}

/** 只更新顶栏四个统计数字。 */
function refreshHeaderStats(): void {
    const s = summarize();
    const nodes = document.querySelectorAll<HTMLElement>("header .stat");
    const values = [String(s.tables), String(s.rows), String(s.errors), String(s.warnings)];
    nodes.forEach((node, i) => {
        const n = node.querySelector(".n");
        if (n && values[i] !== undefined) n.textContent = values[i];
    });
}

/** 撤销一步。 */
function undo(): void {
    const last = state.history.pop();
    if (!last || !state.tableSet) return;
    const table = state.tableSet.tables.find((t) => t.name === last.table);
    const row = table?.rows[last.rowIndex];
    if (!table || !row) return;
    setPath(row, last.field.split("."), last.before);
    state.dirty.delete(cellKey(last.table, last.rowIndex, last.field));
    revalidatePartial();
}

/** 重跑校验，刷新问题列表。 */
/* revalidate 已被 revalidatePartial 取代：全页重绘会打断编辑与输入法。 */

// ---------- 渲染 ----------

function renderSidebar(): HTMLElement {
    const list = el("div", { class: "table-list" });
    if (!state.tableSet) {
        list.appendChild(el("div", { class: "empty", text: "先选择一个 xlsx" }));
        return list;
    }
    for (const table of state.tableSet.tables) {
        const active = table.name === state.currentTable ? " active" : "";
        const issues = state.issues.filter((i) => i.table === table.name);
        const hasError = issues.some((i) => i.level === "error");
        const badge =
            issues.length > 0
                ? el("span", { class: `badge${hasError ? " err" : ""}`, text: String(issues.length) })
                : el("span");
        const item = el("button", { class: "table-item" + active }, [
            el("span", { class: "table-name", text: table.name }),
            el("span", { class: "table-meta", text: `${table.rows.length}` }),
            badge,
        ]);
        item.addEventListener("click", () => {
            state.currentTable = table.name;
            render();
        });
        list.appendChild(item);
    }
    return list;
}

function currentTable(): Table | null {
    if (!state.tableSet || !state.currentTable) return null;
    return state.tableSet.tables.find((t) => t.name === state.currentTable) ?? null;
}

function renderTableArea(): HTMLElement {
    const table = currentTable();
    const area = el("div", { class: "table-area" });
    if (!table) {
        area.appendChild(el("div", { class: "empty big", text: "从左侧选一张表" }));
        return area;
    }

    // 表头只在切换表时重建一次；搜索只替换 tbody。
    area.appendChild(renderTableHead(table));

    const gridWrap = el("div", { class: "grid-wrap" });
    const tableEl = el("table", { class: "grid" });
    tableEl.appendChild(el("thead", {}, [renderHeaderRow(table)]));
    // tbody 单独持有，搜索时只替换它。
    const body = el("tbody");
    body.dataset.role = "rows";
    tableEl.appendChild(body);
    gridWrap.appendChild(tableEl);
    area.appendChild(gridWrap);

    fillRows(body, table);
    return area;
}

/** 表格标题栏：表名、行数、搜索框。 */
function renderTableHead(table: Table): HTMLElement {
    const title = el("h2", { text: `${table.name}（${table.mode}）` });
    const meta = el("span", { class: "muted" });
    meta.dataset.role = "meta";
    updateMeta(meta, table);
    return el("div", { class: "table-head" }, [title, meta, searchBox()]);
}

function updateMeta(node: HTMLElement, table: Table): void {
    const shown = countMatchingRows(table);
    const total = table.rows.length;
    node.textContent = `${total} 行 · sheet ${table.sheet}${shown < total ? ` · 显示 ${shown} 行` : ""}`;
}

/** 表头行。字段名与类型，不随搜索变化。 */
function renderHeaderRow(table: Table): HTMLElement {
    const fields = table.fields.filter((f) => f.exported);
    const header = el("tr");
    header.appendChild(el("th", { class: "rownum", text: "#" }));
    for (const field of fields) {
        const typeText = field.type ? field.type.base + (field.type.isArray ? "[]" : "") : "";
        header.appendChild(
            el("th", {}, [
                el("div", { class: "col-name", text: field.name }),
                el("div", { class: "col-type", text: typeText }),
            ]),
        );
    }
    return header;
}

/** 当前关键词能匹配到的行号。 */
function matchingIndices(table: Table): number[] {
    const keyword = state.search.trim().toLowerCase();
    const fields = table.fields.filter((f) => f.exported);
    const result: number[] = [];
    for (let i = 0; i < table.rows.length; i += 1) {
        if (result.length >= MAX_ROWS) break;
        if (!keyword) {
            result.push(i);
            continue;
        }
        const row = table.rows[i];
        if (!row) continue;
        const hit = fields.some((f) =>
            String(getPath(row, f.name) ?? "").toLowerCase().includes(keyword),
        );
        if (hit) result.push(i);
    }
    return result;
}

function countMatchingRows(table: Table): number {
    return matchingIndices(table).length;
}

/** 填充 tbody。搜索时只调这个，不动表头与搜索框。 */
function fillRows(body: HTMLElement, table: Table): void {
    body.innerHTML = "";
    const fields = table.fields.filter((f) => f.exported);
    const indices = matchingIndices(table);

    // 预先按「行+字段」建问题索引，避免每格都全量扫 state.issues。
    const issueIndex = new Set<string>();
    for (const issue of state.issues) {
        if (issue.table !== table.name || !issue.field) continue;
        issueIndex.add(`${issue.rowIndex}|${issue.field}`);
    }

    // 用 DocumentFragment 批量插入，减少重排。
    const fragment = document.createDocumentFragment();

    for (const i of indices) {
        const row = table.rows[i];
        if (!row) continue;
        const tr = el("tr");
        tr.appendChild(el("td", { class: "rownum", text: String(i + 1) }));
        for (const field of fields) {
            const value = getPath(row, field.name);
            const key = cellKey(table.name, i, field.name);
            const isDirty = state.dirty.has(key);
            const hasIssue = issueIndex.has(`${i + 1}|${field.name}`);
            const cls = ["cell", isDirty ? "dirty" : "", hasIssue ? "has-issue" : ""]
                .filter(Boolean)
                .join(" ");
            const td = el("td", { class: cls });
            const input = el("input", { type: "text", class: "cell-input" });
            input.value = toInputText(value);
            input.dataset.row = String(i);
            input.dataset.field = field.name;
            input.addEventListener("change", () => {
                editCell(table, i, field.name, input.value);
            });
            input.addEventListener("keydown", (e) => {
                if (e.key === "Enter") {
                    e.preventDefault();
                    const target = findNextInput(body, i, field.name);
                    target?.focus();
                    target?.select();
                }
            });
            td.appendChild(input);
            tr.appendChild(td);
        }
        fragment.appendChild(tr);
    }

    if (indices.length === 0) {
        const td = el("td", { class: "empty-row", colspan: String(fields.length + 1) });
        td.textContent = state.search.trim() ? `没有匹配「${state.search}」的行` : "这张表没有数据";
        fragment.appendChild(el("tr", {}, [td]));
    }

    body.appendChild(fragment);
}

/** 找下一行同列的输入框。用 data 属性定位，不依赖 DOM 顺序计算。 */
function findNextInput(body: HTMLElement, rowIndex: number, fieldName: string): HTMLInputElement | null {
    const current = body.querySelector<HTMLInputElement>(
        `input[data-row="${rowIndex}"][data-field="${fieldName}"]`,
    );
    if (!current) return null;
    const tr = current.closest("tr");
    let next = tr?.nextElementSibling as HTMLElement | null;
    while (next) {
        const candidate = next.querySelector<HTMLInputElement>(
            `input[data-field="${fieldName}"]`,
        );
        if (candidate) return candidate;
        next = next.nextElementSibling as HTMLElement | null;
    }
    return null;
}

/** 搜索框。独立于表格，输入时只更新 tbody。 */
function searchBox(): HTMLElement {
    // 用 text 而不是 search：部分浏览器会拦截 IME 组合。
    const input = el("input", {
        type: "text",
        class: "search",
        placeholder: "搜索…",
        autocomplete: "off",
        spellcheck: "false",
    });
    input.value = state.search;

    let timer = 0;
    // 用 input 事件但防抖：中文输入法组合期间不触发重绘。
    input.addEventListener("input", () => {
        state.search = input.value;
        window.clearTimeout(timer);
        timer = window.setTimeout(() => {
            const table = currentTable();
            if (!table) return;
            const body = document.querySelector<HTMLElement>('tbody[data-role="rows"]');
            const meta = document.querySelector<HTMLElement>('[data-role="meta"]');
            if (body) fillRows(body, table);
            if (meta) updateMeta(meta, table);
        }, 180);
    });

    // 输入法组合结束时立即刷新一次，不等防抖。
    input.addEventListener("compositionend", () => {
        state.search = input.value;
        window.clearTimeout(timer);
        const table = currentTable();
        if (!table) return;
        const body = document.querySelector<HTMLElement>('tbody[data-role="rows"]');
        const meta = document.querySelector<HTMLElement>('[data-role="meta"]');
        if (body) fillRows(body, table);
        if (meta) updateMeta(meta, table);
    });

    return input;
}

function renderPreview(): HTMLElement {
    const table = currentTable();
    const panel = el("div", { class: "preview" });
    if (!table) {
        panel.appendChild(el("div", { class: "empty", text: "选一张表后显示导出预览" }));
        return panel;
    }

    const tabs = el("div", { class: "tabs" });
    const kinds: Array<{ k: "json" | "types" | "csv"; label: string }> = [
        { k: "json", label: "JSON" },
        { k: "types", label: "TS 类型" },
        { k: "csv", label: "CSV 镜像" },
    ];
    for (const { k, label } of kinds) {
        const btn = el("button", { class: k === state.previewKind ? "tab active" : "tab", text: label });
        btn.addEventListener("click", () => {
            state.previewKind = k;
            render();
        });
        tabs.appendChild(btn);
    }

    let text = "";
    if (state.previewKind === "json") text = tableToJson(table);
    else if (state.previewKind === "types") text = tableToTypes(table, state.fileName);
    else text = tableToCsv(table);

    const pre = el("pre", { class: "code" });
    pre.textContent = text.length > 40000 ? `${text.slice(0, 40000)}\n…… 已截断` : text;

    panel.appendChild(tabs);
    panel.appendChild(
        el("div", { class: "preview-head" }, [
            el("span", { class: "muted", text: `${text.length} 字符` }),
            copyButton(text),
        ]),
    );
    panel.appendChild(pre);
    return panel;
}

function copyButton(text: string): HTMLElement {
    const btn = el("button", { class: "ghost small", text: "复制" });
    btn.addEventListener("click", async () => {
        try {
            await navigator.clipboard.writeText(text);
            btn.textContent = "已复制";
            setTimeout(() => (btn.textContent = "复制"), 1200);
        } catch {
            btn.textContent = "复制失败";
        }
    });
    return btn;
}

function renderIssues(): HTMLElement {
    const panel = el("div", { class: "issues" });
    panel.dataset.role = "issues";
    if (state.issues.length === 0) {
        panel.appendChild(el("div", { class: "empty ok", text: "没有发现问题。" }));
        return panel;
    }
    const rows = state.issues.slice(0, 200).map((issue) => {
        const tr = el("tr");
        tr.appendChild(el("td", {}, [el("span", { class: `tag ${issue.level}`, text: issue.level })]));
        tr.appendChild(el("td", { text: issue.table ?? "" }));
        tr.appendChild(el("td", { class: "num", text: issue.rowIndex ? String(issue.rowIndex) : "" }));
        tr.appendChild(el("td", { text: issue.field ?? "" }));
        tr.appendChild(el("td", { text: issue.message }));
        tr.addEventListener("click", () => {
            if (issue.table) {
                state.currentTable = issue.table;
                render();
            }
        });
        return tr;
    });
    panel.appendChild(
        el("table", { class: "issue-table" }, [
            el("thead", {}, [
                el("tr", {}, [
                    el("th", { text: "级别" }),
                    el("th", { text: "表" }),
                    el("th", { text: "行" }),
                    el("th", { text: "字段" }),
                    el("th", { text: "说明" }),
                ]),
            ]),
            el("tbody", {}, rows),
        ]),
    );
    if (state.issues.length > 200) {
        panel.appendChild(el("div", { class: "muted", text: `另有 ${state.issues.length - 200} 条未显示` }));
    }
    return panel;
}

function renderToolbar(): HTMLElement {
    const s = summarize();
    const toolbar = el("div", { class: "toolbar" });
    toolbar.dataset.role = "toolbar";
    if (state.history.length > 0) {
        const undoBtn = el("button", { class: "ghost small", text: `撤销（${state.history.length}）` });
        undoBtn.addEventListener("click", undo);
        toolbar.appendChild(undoBtn);
    }
    toolbar.appendChild(
        el("span", { class: "muted", text: s.edits > 0 ? `${s.edits} 处改动` : "未改动" }),
    );
    return toolbar;
}

function render(): void {
    const root = document.getElementById("app");
    if (!root) return;
    root.innerHTML = "";

    const s = summarize();
    const header = el("header", {}, [
        el("h1", { text: "导表工作台" }),
        el("div", { class: "file-name", text: state.fileName || "未选择文件" }),
        el("div", { class: "stats" }, [
            stat(String(s.tables), "表"),
            stat(String(s.rows), "行"),
            stat(String(s.errors), "错误", s.errors > 0 ? "err" : ""),
            stat(String(s.warnings), "警告", s.warnings > 0 ? "warn" : ""),
        ]),
        el("div", { class: "actions" }, [
            downloadButton(),
            uploadLabel(),
        ]),
    ]);

    const main = el("main", { class: "main" }, [
        renderTableArea(),
        renderPreview(),
        el("div", { class: "bottom" }, [
            el("div", { class: "bottom-head" }, [
                el("h3", { text: `校验（${state.issues.length}）` }),
                renderToolbar(),
            ]),
            renderIssues(),
        ]),
    ]);

    root.appendChild(header);
    root.appendChild(el("div", { class: "body" }, [el("aside", { class: "sidebar" }, [renderSidebar()]), main]));
}

function stat(n: string, label: string, kind = ""): HTMLElement {
    return el("div", { class: `stat ${kind}` }, [
        el("div", { class: "n", text: n }),
        el("div", { class: "l", text: label }),
    ]);
}

/** 下载改好的 xlsx。 */
function downloadButton(): HTMLElement {
    const btn = el("button", { class: "primary", text: "导出 xlsx" });
    btn.addEventListener("click", async () => {
        if (!state.tableSet) return;
        btn.textContent = "生成中…";
        try {
            const blob = await buildWorkbookBlob(state.tableSet);
            const url = URL.createObjectURL(blob);
            const a = document.createElement("a");
            a.href = url;
            a.download = state.fileName.replace(/\.xlsx$/i, "") + "_edited.xlsx";
            a.click();
            URL.revokeObjectURL(url);
            btn.textContent = "导出 xlsx";
        } catch (error) {
            btn.textContent = "导出失败";
            console.error(error);
        }
    });
    return btn;
}

/** 把 TableSet 写回 xlsx。用 SheetJS 在浏览器里生成。 */
async function buildWorkbookBlob(tableSet: TableSet): Promise<Blob> {
    const XLSX = await import("xlsx");
    const workbook = XLSX.utils.book_new();
    for (const table of tableSet.tables) {
        const fields = table.fields.filter((f) => f.exported);
        // 五行表头 + 数据
        const labelRow: unknown[] = [];
        const nameRow: unknown[] = [];
        const typeRow: unknown[] = [];
        const commentRow: unknown[] = [];
        for (const field of fields) {
            labelRow.push(field.label ?? field.name);
            nameRow.push(field.name);
            typeRow.push(field.type ? field.type.base + (field.type.isArray ? "[]" : "") : "");
            commentRow.push(field.comment ?? "");
        }
        const aoa: unknown[][] = [labelRow, nameRow, typeRow, commentRow];
        for (const row of table.rows) {
            aoa.push(fields.map((f) => toCellValue(getPath(row, f.name))));
        }
        const sheet = XLSX.utils.aoa_to_sheet(aoa);
        XLSX.utils.book_append_sheet(workbook, sheet, table.sheet.slice(0, 31));
    }
    const buffer = XLSX.write(workbook, { type: "array", bookType: "xlsx" });
    return new Blob([buffer], {
        type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    });
}

function toCellValue(value: unknown): unknown {
    if (value === null || value === undefined) return "";
    if (Array.isArray(value)) return value.join("|");
    if (typeof value === "object") return JSON.stringify(value);
    return value;
}

function uploadLabel(): HTMLElement {
    const input = el("input", { type: "file", accept: ".xlsx,.xlsm", class: "file-input" });
    input.addEventListener("change", async () => {
        const file = input.files?.[0];
        if (!file) return;
        state.fileName = file.name;
        const buffer = await file.arrayBuffer();
        const result = readWorkbookBuffer(buffer, file.name);
        state.tableSet = result.tableSet;
        state.skipped = result.skipped;
        state.history = [];
        state.dirty.clear();
        state.search = "";
        const checked = validate(result.tableSet);
        state.issues = [...result.issues, ...checked.issues];
        state.currentTable = result.tableSet.tables[0]?.name ?? null;
        render();
    });
    return el("label", { class: "upload primary" }, ["选择 xlsx", input]);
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

function setPath(row: Record<string, unknown>, path: string[], value: unknown): void {
    if (path.length === 0) return;
    let cursor: Record<string, unknown> = row;
    for (let i = 0; i < path.length - 1; i += 1) {
        const key = path[i] as string;
        const next = cursor[key];
        if (typeof next !== "object" || next === null || Array.isArray(next)) {
            cursor[key] = {};
        }
        cursor = cursor[key] as Record<string, unknown>;
    }
    cursor[path[path.length - 1] as string] = value;
}

function boot(): void {
    loadMaps();
    render();
}

boot();
