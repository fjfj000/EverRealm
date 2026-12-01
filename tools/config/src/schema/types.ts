/**
 * 导表中间层：所有输入格式（Excel / JSON / csv）都先转成这套结构，
 * 再统一校验、统一输出。工具的计算核心只认这里定义的类型。
 */

/** 字段类型。与规范第 3 节一一对应。 */
export type FieldType =
    | "int"
    | "long"
    | "float"
    | "double"
    | "bool"
    | "string"
    | "text"
    | "datetime"
    | "enum"
    | "struct";

/** 类型声明的解析结果。数组与可空是修饰符，不单独成类型。 */
export interface TypeSpec {
    /** 基础类型名。 */
    base: FieldType;
    /** 是否数组。`int[]` 为 true。 */
    isArray: boolean;
    /** 是否可空。`int?` 为 true。 */
    isNullable: boolean;
    /** 枚举或结构的类型名。`enum#CombatStyle` 的 `CombatStyle`。 */
    namedType?: string;
    /** 字典的值类型。`map<string, int>` 时为 `int`。 */
    mapValue?: string;
}

/** 校验规则。从字段声明里的 `#xxx` 片段解析。 */
export interface Validator {
    kind: "range" | "required" | "unique" | "ref" | "set" | "regex" | "size" | "key" | "inline";
    /** 原始参数，如 `1-100`、`Building`、`A,B,C`。 */
    arg?: string;
}

/** 一个字段（即 Excel 的一列）。 */
export interface Field {
    /** 字段名。英文小写下划线。`#` 前缀表示不导出。 */
    name: string;
    /** 中文显示名。仅用于报告与网页标题。 */
    label?: string;
    /** 注释。仅用于报告，不进产物。 */
    comment?: string;
    /** 类型声明。`null` 表示这一列不参与导出。 */
    type: TypeSpec | null;
    /** 校验规则。 */
    validators: Validator[];
    /** 是否导出。等价于 `type !== null`，单独留字段方便判断。 */
    exported: boolean;
}

/** 表模式。 */
/**
 * 表模式：
 *   list   一行一条记录，导出数组
 *   map    有主键列，导出 {键: 整行}
 *   single 全表只有一条，导出对象
 *   kv     两列 key/value，导出扁平对象 {键: 值}
 */
export type TableMode = "list" | "map" | "single" | "kv";

/** 一行数据。键是字段名，值是已按类型转换后的值。 */
export type Row = Record<string, unknown>;

/** 一张表。 */
export interface Table {
    /** 表名。同时是产物文件名与 TS 类型名。 */
    name: string;
    /** 来源 sheet 名。用于报告定位。 */
    sheet: string;
    mode: TableMode;
    /** `mode` 为 map 时，用哪个字段作键。 */
    keyField?: string;
    fields: Field[];
    rows: Row[];
    /** 表级说明。来自 sheet 的说明行或配置，不进产物。 */
    comment?: string;
}

/** 一个工作簿里的所有表，或跨多个工作簿的合集。 */
export interface TableSet {
    /** 来源文件路径，用于报告。 */
    source: string;
    /** 配置版本，写进产物。 */
    version: number;
    tables: Table[];
}

/** 校验问题。 */
export interface Issue {
    level: "error" | "warning" | "info";
    /** 表名。 */
    table?: string;
    /** sheet 名。 */
    sheet?: string;
    /** 行号，从数据起始行算起。 */
    rowIndex?: number;
    /** 字段名。 */
    field?: string;
    /** 人类可读的问题描述。 */
    message: string;
}

/** 一次导出的结果。 */
export interface ExportResult {
    /** 产出的文件列表。 */
    outputs: string[];
    /** 跳过的 sheet。 */
    skipped: Array<{ sheet: string; reason: string }>;
    issues: Issue[];
    /** 各阶段耗时（毫秒）。 */
    timing: Record<string, number>;
}

/** 支持的输入格式。 */
export type InputFormat = "xlsx" | "json" | "csv";

/** 支持的输出格式。 */
export type OutputFormat = "json" | "typescript" | "csv-mirror";
