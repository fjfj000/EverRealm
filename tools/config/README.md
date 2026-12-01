# 导表工具

把 `config/*.xlsx` 导出为运行时 JSON、TypeScript 类型和 csv 镜像。

**Excel 是唯一权威。** JSON 与类型都是产物，不手改。

## 三层职责

```
模块生成器（各自独立）          统一导表工具            运行时
generate_regions.py  ──xlsx──▶  export --all  ──json──▶ assets/resources/config/
生成_npc.py                     按采纳清单                    ↑
制表人工编辑 ──────────────────▶  校验 + 导出                 游戏读这里
```

| 层 | 管什么 | 不管什么 |
| --- | --- | --- |
| **模块生成器** | 按规则算数据，写规范 xlsx | 不算校验、不写运行时 JSON |
| **导表工具** | 读采纳清单、校验、导出 | 不算业务数据 |
| **运行时** | 只读 JSON | 不读 xlsx |

各模块的 xlsx 放在自己目录下，导表工具通过 `config/adopt.json` 决定采纳哪些。

## 采纳清单

`tools/config/config/adopt.json`：

```json
{
  "adopted": [
    { "module": "country·建筑", "source": "config/Building.xlsx", "output": "country" },
    { "module": "country·行政区划", "source": "docs/.../十国行政区划_规范.xlsx", "output": "country" }
  ],
  "pending": [
    { "module": "...", "source": "...", "reason": "为什么还没采纳" }
  ]
}
```

| 字段 | 含义 |
| --- | --- |
| `module` | 功能模块，仅用于报告分组 |
| `source` | xlsx 路径，相对项目根 |
| `tables` | 要采纳的 sheet 名。空数组表示全部 |
| `output` | 产物子目录，如 `country` → `assets/resources/config/country/` |
| `note` | 备注，进报告 |

另外两个字段：

| 字段 | 含义 |
| --- | --- |
| `pending` | 存在但还没采纳的，写明原因。**不是失败**，是有意推迟 |
| `rejected` | 明确不采纳的，写明理由。避免以后有人反复问「这个表怎么没导」|

## Cocos meta 自动生成

`assets/resources/` 下的 json 与目录都需要 `.meta`，否则 Cocos 编辑器首次打开会自己补一遍，产生大量无意义的 git 变更。

导出时自动补：

- 缺 meta 的 json → 写 `JsonAsset` 格式的 meta
- 缺 meta 的目录 → 写 `directory` 格式
- **已有 meta 不动**（UUID 变了会让场景引用断掉）

日志会显示补了几个：`写出 JSON 13、类型 14、镜像 13、meta 13`

## 运行时加载

`assets/src/config/config-loader.ts`：

```ts
import { loadTable, loadMap } from "../config/config-loader";
import type { Building } from "../../tools/config/generated/country/Building";

// list 表
const buildings = await loadTable<Building>("country", "Building");

// map 表
const byId = await loadMap<Building>("country", "Building");

// 同步读已加载的
const cached = cached<Building[]>("country", "Building");
```

路径约定：`config/<模块>/<表名>`，不带扩展名。

加载失败抛错，不静默返回空数组——配置缺失应该立刻暴露。

## 未登记的表会报警告

sheet 或字段没在映射表里登记时，不再静默变成 `Table1` / `field_3`，而是给警告：

```
[warning] sheet「未知表」未在 sheet-map.json 登记，已用兜底表名 Table1。
[warning] 3 个字段没有英文映射（field_1, field_2, field_3）。
```

工作台的校验面板会显示这些警告，问题不再藏起来。

```bash
node dist/src/cli.js export --all            # 按清单批量导出
node dist/src/cli.js export --all --dry-run  # 只检查
node dist/src/cli.js export --all --clean    # 先清旧产物
```

## 生成器写规范 xlsx

`tools/config/lib/config_writer.py` 是生成器共用的库：

```python
from config_writer import Column, Sheet, write_workbook

write_workbook("config/Region.xlsx", [
    Sheet(
        name="Prefecture",
        columns=[
            Column("id", "编号", "string", "唯一标识"),
            Column("country", "国家", "string"),
            Column("population", "人口", "int"),
        ],
        rows=[["G1.1", "G1 青岚", 7245000]],
    ),
])
```

它保证：
- 五行表头自动生成
- 字段名合法（小写字母开头，只含小写、数字、下划线）
- 类型合法（`int` `float` `bool` `string` `text` 等）
- 列数不匹配、字段名重复等问题**直接抛异常**，不产出半成品

## 用法

```bash
cd tools/config
npm install          # 首次
npx tsc -p tsconfig.json

# 导出单个工作簿
node dist/src/cli.js export --input config/Building.xlsx

# 只检查不写盘
node dist/src/cli.js export --input config/Building.xlsx --dry-run

# 清空旧产物再导出（表名改动后必用）
node dist/src/cli.js export --input config/Building.xlsx --clean

# 把旧 JSON 迁成规范 xlsx（迁移期用）
node dist/src/cli.js migrate --input docs/xxx.json --output config/Xxx.xlsx
```

## 产物位置

| 产物 | 目录 | 进 git |
| --- | --- | --- |
| 运行时 JSON | `assets/resources/config/` | 是 |
| TS 类型 | `tools/config/generated/` | 是 |
| csv 镜像 | `config/mirror/` | 是 |
| 报告 | `tools/config/report/` | 否 |

## Excel 表头五行

| 行 | 内容 | 必填 |
| --- | --- | --- |
| 1 | 中文显示名 | 否 |
| 2 | 英文字段名 | **是（决定是否导出）** |
| 3 | 类型 | 是 |
| 4 | 注释 | 否 |
| 5 起 | 数据 | — |

**第 2 行留空的列不导出**，只存在于 Excel 里给人看。

## 类型写法

| 写法 | 含义 |
| --- | --- |
| `int` `float` `bool` `string` | 基础类型 |
| `int[]` | 数组，值用竖线分隔 |
| `int?` | 可空 |
| `string#ref=Building` | 引用另一张表 |
| `string#key` | 作为 map 的键 |
| `#required` `#unique` `#range=1-100` | 校验器 |

## 校验器

导出前自动校验，结果写进 HTML 报告。

| 校验器 | 写法 | 默认级别 | 说明 |
| --- | --- | --- | --- |
| 必填 | `int#required` | **error** | 空值报错 |
| 唯一 | `string#unique` | **error** | 全表不重复 |
| 范围 | `int#range=1-100` | warning | 数值上下限 |
| 集合 | `string#set=A,B,C` | warning | 值必须在集合内 |
| 正则 | `string#regex=^A\d{3}$` | warning | 格式检查 |
| 长度 | `string#size=1-3` | warning | 容器/字符串长度 |
| 引用 | `string#ref=Building` | warning | 目标表须存在该键 |

**多目标引用**：`string#ref=Building,Ministry`，任一表命中即通过。

**多值引用**：值用竖线分隔 `EC1|EC2`，逐项校验。

### 为什么引用是 warning 而不是 error

数据问题不该阻塞整批导出。引用缺失可能是：
- 策划还在填，暂时指向未来会存在的表
- 该字段本就是「条件说明」而非真引用

两种情况都不该让整个导出失败，但必须在报告里列出来。

### 字典表不做 id 唯一校验

`group` / `key` / `position_total` 这类分组表，`id` 天然重复（同一个职位对应多个人格）。
判据：表里有 `key` 或 `group` 或 `position_total` 列时跳过 id 唯一检查。

## 生成器

算法生成的数据（如 299 个 NPC）不是手填的，走独立流程。

### 网页工作台

浏览器里读 xlsx、浏览表、看校验结果、预览三种导出格式。

### 两种用法

**开发模式**（改代码后热更新）：

```bash
cd tools/config
npm run web:dev      # http://localhost:5174
```

**单文件**（给策划用，双击即开）：

```bash
cd tools/config
npm run build:web    # 产出 dist/web/index.html
```

产物是一个 **358 KB 的自包含 HTML**，js、css、映射表全部内联，不依赖本地服务，也不联网。

### 能编辑

表格里的单元格就是输入框，改完按 Tab 或点击别处即生效：

| 操作 | 效果 |
| --- | --- |
| 改单元格 | 即时校验、即时更新导出预览 |
| 回车 | 跳到下一行同列 |
| 搜索 | 过滤行（整行任一字段包含关键词）|
| 撤销 | 回退上一次改动 |
| 导出 xlsx | 下载改好的工作簿，可回 Excel 继续编辑 |

改动过的单元格显示浅绿底，有问题的显示浅黄底。

### 表头格式自动识别

工作台能读两种表：

| 格式 | 判定 | 用途 |
| --- | --- | --- |
| **五行表头** | 第 2 行全英文标识符、第 3 行全是类型名 | 人工配置表（`config/*.xlsx`）|
| **单行表头** | 其余情况 | 算法产物（如 `十国行政区划.xlsx`）|

单行表头时第 1 行当字段名，类型按列值自动推断。所以任何 xlsx 都能打开编辑，不必先改成五行。

### 界面

| 区域 | 内容 |
| --- | --- |
| 顶栏 | 文件名、表数/行数/错误/警告统计、「选择 xlsx」按钮 |
| 左侧 | 表列表，带问题数徽标，点击切换 |
| 中部 | 数据表格，有问题的单元格高亮 |
| 右侧 | 三种导出预览（JSON / TS 类型 / CSV），一键复制 |
| 底部 | 校验问题列表，点击跳到对应表 |

### 与命令行的关系

**同一套代码。** 页面 import 的是 `src/` 里的解析、校验、序列化模块，所以浏览器看到的和命令行导出的是同一个结果。

写文件仍需命令行：页面里的预览只做展示，落盘走 `npm run export`。

### 浏览器专用适配

`src/adapters/browser-excel.ts` 是浏览器的 xlsx 读取实现，用 SheetJS（体积小），逻辑与 Node 版的 `excel.ts` 对齐：五行表头、跳过规则、字段名翻译、嵌套展开全部一致。

## 退出码

命令行按问题严重度返回不同退出码，CI 可据此判断：

| 码 | 含义 |
| --- | --- |
| 0 | 干净，无问题 |
| 1 | 有警告（数据问题，已导出）|
| 2 | 有错误（未导出）或参数错误 |

加 `--force` 可在有错误时强制导出（退出码仍为 2）。

## 目录

```
config/NobleRoster_Override.xlsx        人工覆盖（可选）
tools/config/generated/NobleRoster.json  生成结果（可重跑覆盖）
assets/resources/config/NobleRoster.json 最终产物
```

### 三种模式

| 模式 | 命令 | 行为 |
| --- | --- | --- |
| `generate` | `--mode generate` | 只生成，不读覆盖，不写运行时 |
| `merge`（默认） | `--mode merge` | 生成 + 应用覆盖 + 写运行时 |
| `diff` | `--mode diff` | 生成 + 应用覆盖，只报告与现有产物的差异 |

```bash
# 先生成
python3 docs/角色/NPC/工具/生成_npc.py

# 再合并到运行时
node dist/src/cli.js gen --name NobleRoster --data docs/角色/NPC/产出/npc.json --mode merge
```

### 覆盖表怎么写

只写想改的字段，**留空表示保留生成值**：

| 行 | 编号 | 姓名 | 人格 | 忠诚 |
| --- | --- | --- | --- | --- |
| 1 | 编号 | 姓名 | 人格 | 忠诚 |
| 2 | `id` | `name` | `persona` | `loyalty` |
| 3 | `string` | `string` | `string` | `int` |
| 4 | 必填 | 留空保留 | 留空保留 | 留空保留 |
| 5 | `N3ADA87A8` | 岳岑 | 正直 | 95 |
| 6 | `N8CD292D0` | | 聪慧 | |

效果：第一个人的姓名、人格、忠诚都被覆盖；第二个人只改人格。

### 覆盖的校验

| 情形 | 行为 |
| --- | --- |
| 覆盖的 id 不存在 | **报错**并列出，不写入 |
| 覆盖的字段不存在 | 警告，跳过该字段 |
| 字段值留空 | 保留生成值，不算覆盖 |
| 生成结果新增了行 | 追加，覆盖表无需改动 |
| 生成结果减少了行 | diff 模式会报「删除 N 条」 |

### 为什么生成结果不直接改

如果直接改运行时产物：
- 重跑生成器会覆盖，改动丢失
- 改了什么没有记录，无法审查
- 无法区分「规则算出来的」和「人手调的」

覆盖表把这三点都解决了。

## 报告

每次导出写 `tools/config/report/latest.html`，另存一份带时间戳的历史（保留最近 20 份）。

报告包含：

| 区块 | 内容 |
| --- | --- |
| 汇总 | 导出的表、跳过的 sheet、错误数、警告数、产物数 |
| 跳过清单 | 哪些 sheet 被跳过及原因 |
| 问题明细 | 表 / 行号 / 字段 / 描述，行号是 Excel 实际行号 |
| 产物清单 | 路径与大小 |
| 耗时 | 各阶段毫秒数 |

## 跳过的 sheet

以下情况静默跳过，只记进报告，不报错：

- sheet 名以 `#` 或 `_` 开头
- sheet 行数不足五行
- 没有任何导出字段

## 嵌套与字典

### 嵌套对象（点号列）

字段名用点号，导出时自动展开成嵌套对象：

| 第2行 | 第3行 | 值 |
| --- | --- | --- |
| `settlement.jun` | `int` | `4` |
| `settlement.capital_county` | `int` | `2` |

导出：`{"settlement": {"jun": 4, "capital_county": 2}}`

### 数组（竖线分隔）

| 第2行 | 第3行 | 值 |
| --- | --- | --- |
| `terrains` | `string[]` | `山林\|平原\|丘陵` |

导出：`{"terrains": ["山林","平原","丘陵"]}`

### 字典（纵向行）

不能横向铺开（20 个人格模板会变 20 列）。用三列纵向：

| position_total | key | weight |
| --- | --- | --- |
| 君主 | 沉毅 | 20 |
| 君主 | 聪慧 | 15 |

导出：`{"君主": {"沉毅": 20, "聪慧": 15}}`

判定规则：字典的键是英文标识符时按**嵌套对象**拍平；键是中文（人格名、属性名）时按**字典**展开成行。

## sheet 名映射

**两份映射文件**，都是纯配置，改了不用重编译：

| 文件 | 作用 |
| --- | --- |
| `config/sheet-map.json` | 中文 sheet 名 → 英文表名 |
| `config/field-map.json` | 中文列名 → 英文字段名 |

未登记的 sheet 用 `TableN` 兜底，未登记的列用 `field_N` 兜底——都不会产生中文标识符。

## 网页工作台

浏览器里读 xlsx、浏览表、看校验结果、预览三种导出格式。

### 两种用法

**开发模式**（改代码后热更新）：

```bash
cd tools/config
npm run web:dev      # http://localhost:5174
```

**单文件**（给策划用，双击即开）：

```bash
cd tools/config
npm run build:web    # 产出 dist/web/index.html
```

产物是一个 **358 KB 的自包含 HTML**，js、css、映射表全部内联，不依赖本地服务，也不联网。

### 能编辑

表格里的单元格就是输入框，改完按 Tab 或点击别处即生效：

| 操作 | 效果 |
| --- | --- |
| 改单元格 | 即时校验、即时更新导出预览 |
| 回车 | 跳到下一行同列 |
| 搜索 | 过滤行（整行任一字段包含关键词）|
| 撤销 | 回退上一次改动 |
| 导出 xlsx | 下载改好的工作簿，可回 Excel 继续编辑 |

改动过的单元格显示浅绿底，有问题的显示浅黄底。

### 表头格式自动识别

工作台能读两种表：

| 格式 | 判定 | 用途 |
| --- | --- | --- |
| **五行表头** | 第 2 行全英文标识符、第 3 行全是类型名 | 人工配置表（`config/*.xlsx`）|
| **单行表头** | 其余情况 | 算法产物（如 `十国行政区划.xlsx`）|

单行表头时第 1 行当字段名，类型按列值自动推断。所以任何 xlsx 都能打开编辑，不必先改成五行。

### 界面

| 区域 | 内容 |
| --- | --- |
| 顶栏 | 文件名、表数/行数/错误/警告统计、「选择 xlsx」按钮 |
| 左侧 | 表列表，带问题数徽标，点击切换 |
| 中部 | 数据表格，有问题的单元格高亮 |
| 右侧 | 三种导出预览（JSON / TS 类型 / CSV），一键复制 |
| 底部 | 校验问题列表，点击跳到对应表 |

### 与命令行的关系

**同一套代码。** 页面 import 的是 `src/` 里的解析、校验、序列化模块，所以浏览器看到的和命令行导出的是同一个结果。

写文件仍需命令行：页面里的预览只做展示，落盘走 `npm run export`。

### 浏览器专用适配

`src/adapters/browser-excel.ts` 是浏览器的 xlsx 读取实现，用 SheetJS（体积小），逻辑与 Node 版的 `excel.ts` 对齐：五行表头、跳过规则、字段名翻译、嵌套展开全部一致。

## 退出码

命令行按问题严重度返回不同退出码，CI 可据此判断：

| 码 | 含义 |
| --- | --- |
| 0 | 干净，无问题 |
| 1 | 有警告（数据问题，已导出）|
| 2 | 有错误（未导出）或参数错误 |

加 `--force` 可在有错误时强制导出（退出码仍为 2）。

## 目录

```
tools/config/
├── src/
│   ├── schema/types.ts          中间层类型定义
│   ├── adapters/
│   │   ├── type-parser.ts       类型声明解析
│   │   ├── value-converter.ts   单元格值转换
│   │   └── excel.ts             xlsx → TableSet
│   ├── emit/
│   │   ├── json.ts              → 运行时 JSON
│   │   ├── typescript.ts        → TS 类型
│   │   └── csv-mirror.ts        → csv 镜像
│   ├── migrate.ts               旧 JSON → xlsx
│   └── cli.ts                   命令行入口
└── config/sheet-map.json        sheet 名映射
```

## 设计要点

- **中间层统一**：Excel / JSON / csv 都先转成 `TableSet`，再统一校验与输出。
- **错误阻塞，警告不阻塞**：数据问题记警告继续导出，结构问题才中断。
- **表名必须英文**：因为它会变成 JSON 键名和 TS 类型名。
- **字段名不转驼峰**：导出保持 `action_name` 原名，避免 Excel 与代码两套命名。
- **csv 镜像只为 diff**：xlsx 是二进制，git 看不到改了什么；csv 让改动可 review。

## 规范

完整规范见 `docs/导表方案.md`。
