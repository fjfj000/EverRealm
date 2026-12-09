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
import type { Field, Issue, Row, Table, TableSet } from "../src/schema/types.js";

/** 一次单元格编辑，用于撤销。 */
interface CellEditRecord {
    kind: "cell";
    table: string;
    rowIndex: number;
    field: string;
    before: unknown;
    after: unknown;
}

/**
 * 结构改动（插删行、插删列）的撤销记录。
 *
 * 这里存整表快照而不是逐格 diff：表最多几百行，快照很便宜；
 * 而逐格 diff 在「删掉第 3 行」之后所有下标都位移，
 * 稍不注意就会把撤销写到错误的位置。快照还原一定正确。
 */
interface StructEditRecord {
    kind: "struct";
    table: string;
    /** 给撤销按钮看的描述，如「在第 5 行插入一行」。 */
    label: string;
    beforeRows: Row[];
    beforeFields: Field[];
}

type EditRecord = CellEditRecord | StructEditRecord;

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
    /**
     * 仅查看、不导出的 sheet（名字以 _ 或 # 开头的）。
     *
     * 导表规范里这些 sheet 不进运行时，但工作台是编辑器，
     * 策划需要能看到它们的内容。所以照样解析成表放进列表，
     * 只是不做校验、不写进导出预览与 xlsx 产物。
     */
    viewOnly: Set<string>;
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
    viewOnly: new Set<string>(),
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
    state.history.push({ kind: "cell", table: table.name, rowIndex, field: fieldName, before, after });
    state.dirty.add(cellKey(table.name, rowIndex, fieldName));
    revalidatePartial();
}

// ---------- 行列增删 ----------

/**
 * 让菜单在展开时自动选择向上或向下弹出。
 *
 * 表格在 .grid-wrap 里滚动，绝对定位的浮层超出容器就会被裁。
 * 展开瞬间量一下可用空间：下方放不下就向上弹。
 * 用 scrollHeight 而不是 getBoundingClientRect 的差，
 * 因为容器本身还有滚动位置。
 */
function attachMenuFlip(menu: HTMLDetailsElement): void {
    const list = menu.querySelector<HTMLElement>(".row-menu-list, .col-menu-list");
    if (!list) return;
    menu.addEventListener("toggle", () => {
        if (!menu.open) return;
        // 同时只能开一个菜单：收起其它的
        document.querySelectorAll<HTMLDetailsElement>("details.row-menu[open], details.col-menu[open]").forEach((other) => {
            if (other !== menu) other.open = false;
        });
        list.classList.remove("flip-up");
        const wrap = menu.closest<HTMLElement>(".grid-wrap");
        if (!wrap) return;
        const menuRect = menu.getBoundingClientRect();
        const wrapRect = wrap.getBoundingClientRect();
        const listHeight = list.scrollHeight + 8;
        const spaceBelow = wrapRect.bottom - menuRect.bottom;
        if (spaceBelow < listHeight && menuRect.top - wrapRect.top > listHeight) {
            list.classList.add("flip-up");
        }
    });
}

/** 点空白处收起所有行列菜单。全局注册一次。 */
function bindMenuDismiss(): void {
    document.addEventListener("click", (e) => {
        const target = e.target;
        if (target instanceof Element && target.closest(".row-menu, .col-menu")) return;
        document.querySelectorAll<HTMLDetailsElement>("details.row-menu[open], details.col-menu[open]").forEach((d) => {
            d.open = false;
        });
    });
}

/** 记录一次结构改动的前态，供撤销使用。 */
function pushStructEdit(table: Table, label: string): void {
    state.history.push({
        kind: "struct",
        table: table.name,
        label,
        beforeRows: structuredClone(table.rows),
        beforeFields: structuredClone(table.fields),
    });
}

/** 按字段类型造一个空值。新建行、新建列都用它，避免出现 undefined。 */
function emptyValueFor(field: Field): unknown {
    const spec = field.type;
    if (!spec) return "";
    if (spec.isArray) return [];
    switch (spec.base) {
        case "int":
        case "long":
        case "float":
        case "double":
            return 0;
        case "bool":
            return false;
        default:
            return "";
    }
}

/** 造一个符合表结构的空行。 */
function emptyRow(table: Table): Row {
    const row: Row = {};
    for (const field of table.fields) {
        if (!field.exported) continue;
        setPath(row, field.name.split("."), emptyValueFor(field));
    }
    return row;
}

/**
 * 在第 index 行之前插入一行；index 等于行数时追加到末尾。
 *
 * 新行的 id 留空，强制策划填。自动编个 K043 会让「引用不存在」
 * 这类问题藏起来，不如让校验器直接报必填。
 */
function insertRow(table: Table, index: number): void {
    const at = Math.max(0, Math.min(index, table.rows.length));
    pushStructEdit(table, `在第 ${at + 1} 行插入一行`);
    table.rows.splice(at, 0, emptyRow(table));
    afterStructChange(table, at);
}

/** 删除一行。 */
function deleteRow(table: Table, index: number): void {
    if (index < 0 || index >= table.rows.length) return;
    pushStructEdit(table, `删除第 ${index + 1} 行`);
    table.rows.splice(index, 1);
    afterStructChange(table, Math.min(index, table.rows.length - 1));
}

/** 复制一行并插到它下面。比从空白行开始填快得多，是最常用的操作。 */
function duplicateRow(table: Table, index: number): void {
    const source = table.rows[index];
    if (!source) return;
    pushStructEdit(table, `复制第 ${index + 1} 行`);
    table.rows.splice(index + 1, 0, structuredClone(source));
    afterStructChange(table, index + 1);
}

/** 上移一行。 */
function moveRow(table: Table, index: number, delta: number): void {
    const target = index + delta;
    if (target < 0 || target >= table.rows.length) return;
    pushStructEdit(table, `移动第 ${index + 1} 行`);
    const [row] = table.rows.splice(index, 1);
    if (row) table.rows.splice(target, 0, row);
    afterStructChange(table, target);
}

/**
 * 插入一列。新列默认导出，类型先给 string，名字由策划改。
 *
 * 插在末尾而不是当前列右侧：现有表的列顺序在导表规范里有意义
 * （id 在最前，说明列在后），随手插中间容易打乱。想挪位置用「左移/右移」。
 */
function insertColumn(table: Table, index: number): void {
    const at = Math.max(0, Math.min(index, table.fields.length));
    const fieldName = nextColumnName(table);
    pushStructEdit(table, `插入列 ${fieldName}`);

    const field: Field = {
        name: fieldName,
        label: fieldName,
        comment: "",
        type: { base: "string", isArray: false, isNullable: false },
        validators: [],
        exported: true,
    };
    table.fields.splice(at, 0, field);
    // 每行补上新字段的空值，否则导出时这一列全是 undefined
    for (const row of table.rows) {
        setPath(row, field.name.split("."), "");
    }
    afterStructChange(table);
}

/** 生成一个不重名的列名。 */
function nextColumnName(table: Table): string {
    const used = new Set(table.fields.map((f) => f.name));
    for (let i = 1; i < 1000; i += 1) {
        const name = `field_${i}`;
        if (!used.has(name)) return name;
    }
    return `field_${Date.now()}`;
}

/** 删除一列。id 列不允许删——它是主键，删了整张表失去意义。 */
function deleteColumn(table: Table, index: number): void {
    const field = table.fields[index];
    if (!field) return;
    if (field.name === "id" || field.name === table.keyField) {
        showToast("id 是主键，不能删除");
        return;
    }
    pushStructEdit(table, `删除列 ${field.name}`);
    table.fields.splice(index, 1);
    for (const row of table.rows) {
        delete row[field.name];
    }
    afterStructChange(table);
}

/** 左右移动一列，调整导出顺序。 */
function moveColumn(table: Table, index: number, delta: number): void {
    const target = index + delta;
    if (target < 0 || target >= table.fields.length) return;
    pushStructEdit(table, `移动列 ${table.fields[index]?.name ?? ""}`);
    const [field] = table.fields.splice(index, 1);
    if (field) table.fields.splice(target, 0, field);
    afterStructChange(table);
}

/**
 * 结构改动后的统一收尾。
 *
 * 直接整页重绘：表结构变了，表头、行号、列宽、导出预览全都要重算，
 * 局部刷新省不了多少，反而容易漏掉某处。
 */
function afterStructChange(table: Table, jumpToRow?: number): void {
    state.dirty.clear();
    render();
    if (jumpToRow !== undefined && jumpToRow >= 0) {
        scrollToRow(jumpToRow);
    }
    if (table.rows.length === 0) showToast("这张表现在没有数据行");
}

/** 把某一行滚到视野内，用于插入后定位。 */
function scrollToRow(rowIndex: number): void {
    const row = document.querySelector<HTMLElement>(`tbody tr[data-row-index="${rowIndex}"]`);
    row?.scrollIntoView({ block: "center" });
    const input = row?.querySelector<HTMLElement>(".cell-input");
    input?.focus();
}

/** 底部短暂提示。 */
let toastTimer: number | undefined;
function showToast(text: string): void {
    let node = document.querySelector<HTMLElement>('[data-role="toast"]');
    if (!node) {
        node = el("div", { class: "toast" });
        node.dataset.role = "toast";
        document.body.appendChild(node);
    }
    node.textContent = text;
    node.classList.add("show");
    if (toastTimer !== undefined) window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(() => node?.classList.remove("show"), 2200);
}

/**
 * 重跑校验并局部刷新。
 *
 * 不调 render()：整页重绘会销毁正在编辑的输入框、丢焦点、
 * 打断输入法组合。只更新受影响的几处。
 */
function revalidatePartial(): void {
    if (!state.tableSet) return;
    // 视图页不参与校验，否则 _公共池40条 这类说明页会刷出一堆无关警告。
    const exportable: TableSet = {
        ...state.tableSet,
        tables: state.tableSet.tables.filter((t) => !state.viewOnly.has(t.sheet)),
    };
    state.issues = validate(exportable).issues;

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
        // 保留长期存在的类（cell-longtext 决定列宽），只重算状态类。
        // 直接赋值 className 会把长文本列的标记冲掉，textarea 就退回窄宽度。
        const keep = td.classList.contains("cell-longtext") ? "cell cell-longtext" : "cell";
        td.className = [keep, isDirty ? "dirty" : "", hasIssue ? "has-issue" : ""]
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
    if (!table) return;

    if (last.kind === "cell") {
        const row = table.rows[last.rowIndex];
        if (!row) return;
        setPath(row, last.field.split("."), last.before);
        state.dirty.delete(cellKey(last.table, last.rowIndex, last.field));
        revalidatePartial();
        return;
    }

    // 结构改动：整表还原。行与列要一起还原，
    // 否则撤销「插入列」后会留下没有对应列的多余键。
    table.rows = last.beforeRows;
    table.fields = last.beforeFields;
    state.dirty.clear();
    render();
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
        const isViewOnly = state.viewOnly.has(table.sheet);
        const badge =
            issues.length > 0
                ? el("span", { class: `badge${hasError ? " err" : ""}`, text: String(issues.length) })
                : el("span");
        const item = el("button", { class: "table-item" + active }, [
            el("span", { class: "table-name", text: table.name }),
            // 视图页标出来，免得以为它也会被导出
            isViewOnly ? el("span", { class: "badge view", text: "不导出" }) : el("span"),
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

/** 表格标题栏：表名、行数、追加行、搜索框。 */
function renderTableHead(table: Table): HTMLElement {
    const title = el("h2", { text: `${table.name}（${table.mode}）` });
    const meta = el("span", { class: "muted" });
    meta.dataset.role = "meta";
    updateMeta(meta, table);

    const tools = el("div", { class: "table-tools" });
    const addRowBtn = el("button", { class: "ghost small", text: "＋ 追加行" });
    addRowBtn.title = "在表格末尾新增一行";
    addRowBtn.addEventListener("click", () => insertRow(table, table.rows.length));
    tools.appendChild(addRowBtn);

    const addColBtn = el("button", { class: "ghost small", text: "＋ 追加列" });
    addColBtn.title = "在表格末尾新增一列";
    addColBtn.addEventListener("click", () => insertColumn(table, table.fields.length));
    tools.appendChild(addColBtn);

    tools.appendChild(searchBox());

    return el("div", { class: "table-head" }, [title, meta, tools]);
}

function updateMeta(node: HTMLElement, table: Table): void {
    const shown = countMatchingRows(table);
    const total = table.rows.length;
    node.textContent = `${total} 行 · sheet ${table.sheet}${shown < total ? ` · 显示 ${shown} 行` : ""}`;
}

/** 表头行。字段名、类型、列操作。 */
function renderHeaderRow(table: Table): HTMLElement {
    const fields = table.fields.filter((f) => f.exported);
    const header = el("tr");
    // 行操作列的表头放「追加行」按钮
    const opTh = el("th", { class: "op-col" }, [
        el("div", { class: "col-name", text: "行" }),
        el("div", { class: "col-type", text: "操作" }),
    ]);
    header.appendChild(opTh);
    header.appendChild(el("th", { class: "rownum", text: "#" }));

    fields.forEach((field) => {
        const typeText = field.type ? field.type.base + (field.type.isArray ? "[]" : "") : "";
        // 长文本列的表头标注类型，同时加宽，与下方 textarea 对齐
        const thClass = field.type?.base === "text" ? "col-wide" : "";
        const index = table.fields.indexOf(field);
        const th = el("th", { class: thClass }, [
            el("div", { class: "col-head" }, [
                el("span", { class: "col-name", text: field.name }),
                columnMenu(table, index, field),
            ]),
            el("div", { class: "col-type", text: typeText }),
        ]);
        header.appendChild(th);
    });
    return header;
}

/**
 * 列操作菜单。用 details/summary 实现，点击外部自动收起，
 * 不需要额外维护展开状态。
 */
function columnMenu(table: Table, index: number, field: Field): HTMLElement {
    const details = el("details", { class: "col-menu" });
    details.appendChild(el("summary", { class: "col-menu-btn", title: "列操作", text: "⋯" }));
    const list = el("div", { class: "col-menu-list" });

    const addItem = (text: string, onClick: () => void, danger = false): void => {
        const item = el("button", { class: `col-menu-item${danger ? " danger" : ""}`, text });
        item.addEventListener("click", (e) => {
            e.preventDefault();
            e.stopPropagation();
            details.open = false;
            onClick();
        });
        list.appendChild(item);
    };

    addItem("左侧插入列", () => insertColumn(table, index));
    addItem("右侧插入列", () => insertColumn(table, index + 1));
    addItem("左移此列", () => moveColumn(table, index, -1));
    addItem("右移此列", () => moveColumn(table, index, 1));
    addItem("删除此列", () => deleteColumn(table, index), true);

    details.appendChild(list);
    attachMenuFlip(details);
    return details;
}

/**
 * 行操作单元格。默认收起成「+」，展开后是插入/复制/上移/下移/删除。
 *
 * 用 details 而不是 hover 菜单：hover 在长表格里容易误触，
 * 而且键盘用户拿不到。details 点击展开、点外部收起，行为最稳。
 */
function rowMenu(table: Table, index: number): HTMLElement {
    const td = el("td", { class: "op-col" });
    const details = el("details", { class: "row-menu" });
    details.appendChild(el("summary", { class: "row-menu-btn", title: "行操作", text: "+" }));
    const list = el("div", { class: "row-menu-list" });

    const addItem = (text: string, onClick: () => void, danger = false): void => {
        const item = el("button", { class: `row-menu-item${danger ? " danger" : ""}`, text });
        item.addEventListener("click", (e) => {
            e.preventDefault();
            e.stopPropagation();
            details.open = false;
            onClick();
        });
        list.appendChild(item);
    };

    addItem("上方插入行", () => insertRow(table, index));
    addItem("下方插入行", () => insertRow(table, index + 1));
    addItem("复制此行", () => duplicateRow(table, index));
    addItem("上移", () => moveRow(table, index, -1));
    addItem("下移", () => moveRow(table, index, 1));
    addItem("删除此行", () => deleteRow(table, index), true);

    details.appendChild(list);
    attachMenuFlip(details);
    td.appendChild(details);
    return td;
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
        tr.dataset.rowIndex = String(i);
        tr.appendChild(rowMenu(table, i));
        tr.appendChild(el("td", { class: "rownum", text: String(i + 1) }));
        for (const field of fields) {
            const value = getPath(row, field.name);
            const key = cellKey(table.name, i, field.name);
            const isDirty = state.dirty.has(key);
            const hasIssue = issueIndex.has(`${i + 1}|${field.name}`);
            const cls = ["cell", isDirty ? "dirty" : "", hasIssue ? "has-issue" : ""]
                .filter(Boolean)
                .join(" ");
            // text 类型是长描述（comment、限制说明等），用 textarea 才能看全；
            // 其余类型仍用单行 input，保持紧凑。
            const isLongText = field.type?.base === "text";
            const td = el("td", { class: cls });
            if (isLongText) td.classList.add("cell-longtext");
            const input: HTMLInputElement | HTMLTextAreaElement = isLongText
                ? el("textarea", { class: "cell-input cell-textarea" })
                : el("input", { type: "text", class: "cell-input" });
            input.value = toInputText(value);
            input.dataset.row = String(i);
            input.dataset.field = field.name;
            input.addEventListener("change", () => {
                editCell(table, i, field.name, input.value);
                // 长文本改完可能变长或变短，重算一次高度
                if (input instanceof HTMLTextAreaElement) {
                    input.style.height = "auto";
                    input.style.height = `${input.scrollHeight}px`;
                }
            });
            // textarea 里回车要换行，不能跳格；Ctrl/Cmd+Enter 才跳下一行。
            // input 是 input/textarea 的联合类型，addEventListener 会退化成通用 Event，
            // 这里用 instanceof 收窄，拿到 KeyboardEvent 的属性。
            input.addEventListener("keydown", (e) => {
                if (!(e instanceof KeyboardEvent)) return;
                const isTextarea = input instanceof HTMLTextAreaElement;
                const enterMoves = isTextarea ? (e.metaKey || e.ctrlKey) : true;
                if (e.key === "Enter" && enterMoves) {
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

    // textarea 高度兜底：field-sizing 尚未全浏览器支持，
    // 这里按内容把高度撑开，保证长 comment 一进来就是全文可见。
    autoSizeTextareas(body);
}

/**
 * 让所有长文本输入框按内容自动撑高。
 *
 * 先把高度归零再读 scrollHeight，否则只会越长越高、缩不回去。
 * 上限由 CSS 的 max-height 兜住，超出部分用内部滚动。
 */
function autoSizeTextareas(scope: HTMLElement): void {
    const areas = scope.querySelectorAll<HTMLTextAreaElement>("textarea.cell-textarea");
    for (const area of areas) {
        area.style.height = "auto";
        area.style.height = `${area.scrollHeight}px`;
    }
}

/** 找下一行同列的输入框。用 data 属性定位，不依赖 DOM 顺序计算。 */
function findNextInput(body: HTMLElement, rowIndex: number, fieldName: string): HTMLInputElement | null {
    // 长文本列用 textarea 渲染，所以查询要同时覆盖 input 与 textarea。
    const selector = `input[data-row="${rowIndex}"][data-field="${fieldName}"], textarea[data-row="${rowIndex}"][data-field="${fieldName}"]`;
    const current = body.querySelector<HTMLInputElement>(selector);
    if (!current) return null;
    const tr = current.closest("tr");
    let next = tr?.nextElementSibling as HTMLElement | null;
    while (next) {
        const candidate = next.querySelector<HTMLInputElement>(
            `input[data-field="${fieldName}"], textarea[data-field="${fieldName}"]`,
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
    // 视图页给一句提示：内容能编辑、能看，但不会进导出产物。
    if (state.viewOnly.has(table.sheet)) {
        panel.appendChild(
            el("div", {
                class: "view-only-note",
                text: "这张 sheet 以 _ 或 # 开头，只在工作台查看，不参与校验，也不写进导出的 xlsx 与运行时 JSON。",
            }),
        );
    }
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
        // 视图页（_ 或 # 开头）也要写回。
        // 它们只是不进运行时 JSON，但仍是 xlsx 里的真实内容：
        // 漏掉的话，导出再打开就丢表了。是否导出只影响运行产物，不影响源文件。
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

        // 带 _ 或 # 前缀的 sheet 只查看不导出：它们的表名以该前缀开头。
        // 用 skipped 里的原因标记判断，不重复解析一遍文件名。
        state.viewOnly = new Set(
            result.skipped
                .filter((s) => s.reason.includes("仅查看"))
                .map((s) => s.sheet),
        );

        // 只校验会导出的表。视图页是给人看的说明，不参与业务校验。
        const exportable: TableSet = {
            ...result.tableSet,
            tables: result.tableSet.tables.filter((t) => !state.viewOnly.has(t.sheet)),
        };
        const checked = validate(exportable);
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
    // 菜单的「点外部收起」只注册一次，不随 render 重建，
    // 否则每渲染一次就多一个监听器，越点越多。
    bindMenuDismiss();
    render();
}

boot();
