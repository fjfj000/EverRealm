# GitHub 仓库上传管理手册

本手册规范 `EverRealm` 的 Git 提交身份、提交前质量门禁、推送流程与常见异常处理。

---

## 一、仓库元信息与凭据现状

| 项 | 值 |
| --- | --- |
| 远程仓库 | `origin = https://github.com/fjfj000/EverRealm.git` |
| 默认主分支 | `master` |
| 本地凭据助手 | 已在仓库本地 `.git/config` 绑定 `credentials.everrealm.json` |
| 提交作者与提交者 | 名称 `vv_ciki`，邮箱 `1074717218@qq.com` |

### 硬性安全与身份红线

1. **严禁修改 `git config`**：不得执行 `git config user.name` 或 `git config user.email`（无论 `--local` 还是 `--global`）。提交身份只能通过当次命令的环境变量注入（见 `.cursor/rules/everrealm-git-identity.mdc`）。
2. **严禁泄露 Token**：不得在命令、URL（如 `https://token@github.com/...`）、文档、提交信息或对话中输出任何 GitHub PAT。

---

## 二、执行边界策略

| 用户意图 | 执行策略 |
| --- | --- |
| 用户**明确要求**提交、上传、推送（如「提交代码」「推到 GitHub」「上传一下」「commit & push」） | 执行「提交前门禁」→ 若无阻断问题，**默认按逻辑主题分批** `commit`（无需用户再专门说明「按主题分批」）并 `push` → 回报各 commit hash、变更摘要与远端结果 |
| 用户**未明确要求**提交（日常改文档、写工具、调代码） | 仅可按需展示 `git status` 盘点与建议的提交信息，**不擅自执行 commit / push** |
| 门禁检出任何阻断项（敏感文件、误入 `.DS_Store`、非本次任务的未跟踪/脏文件、冲突等） | **立刻暂停**，列出问题清单交由用户确认后再决定暂存范围 |

---

## 三、标准提交与推送工作流

```text
发布检查进度：
- [ ] 1. 盘点工作区状态（git status / git diff --stat）
- [ ] 2. 通过提交前质量门禁（无垃圾文件/无断链/产物与 meta 完整）
- [ ] 3. 精确暂存本次目标文件（git add <paths...>）
- [ ] 4. 以 vv_ciki 环境变量身份创建合规提交
- [ ] 5. 非交互推送并确认远端同步状态
```

### 第 1 步：盘点状态

```bash
git status -u
git diff --stat
```

### 第 2 步：提交前质量门禁

逐项核对，任一项异常即暂停处理：

- **禁止误提交垃圾或敏感文件**：检查是否存在 `.DS_Store`、临时日志、密钥/token 文件、`tools/config/report/` 或未忽略的缓存产物。
- **禁止盲目 `git add -A`**：若工作区同时存在非本次任务的未跟踪文件或修改，**只精确暂存本次确认要提交的文件**，并向用户说明哪些未纳入。
- **Cocos `.meta` 成对性**：检查 `assets/` 下新增目录或文件是否带齐 `.meta`，删除文件时是否一并清理旧 `.meta`，避免孤儿 `.meta`。
- **配置表产物一致性**：若本次改动了 `config/*.xlsx` 或生成器输入，确认已运行 `tools/config` 导出，使 JSON / TS / CSV / `.meta` 与源表同步。
- **关联文档一致性**：若本次改动了核心策划/技术文档、工具或子 Skill，确认已按 `workspace-map.md` 同步更新 `docs/README.md` 与对应双文档。
- **封存区红线**：除非用户执行了正式【解冻】或维护 `废弃/README.md`，确认未误改动 `废弃/`。

### 第 3 步：精确暂存与合规提交

提交信息采用 Conventional Commits + 简明中文描述（与仓库现有历史保持一致）：

| 前缀 | 适用场景 | 示例 |
| --- | --- | --- |
| `feat:` | 新功能、新玩法系统、新工具或新 Skill | `feat: 新增项目统筹总控 Skill 与文档总索引` |
| `fix:` | 修复缺陷、脚本问题或孤儿 `.meta` | `fix: 修复导表工具空目录 meta 丢失问题` |
| `docs:` | 策划文档、技术文档、评审文档与 README 更新 | `docs: 补充出征与战斗系统 v2.1 基线文档` |
| `refactor:` | 结构重组、归档整理、无行为变化重构 | `refactor: 整理世界设定模块目录结构` |
| `chore:` | 工程配置、构建脚本、依赖与常规维护 | `chore: 更新 .gitignore 忽略临时产物` |
| `test:` | 验收脚本、测试用例与模拟验证脚本 | `test: 补充战斗仇恨与命中守恒测试` |

执行提交命令（固定模板）：

```bash
git add <具体路径1> <具体路径2>

GIT_AUTHOR_NAME=vv_ciki \
GIT_AUTHOR_EMAIL=1074717218@qq.com \
GIT_COMMITTER_NAME=vv_ciki \
GIT_COMMITTER_EMAIL=1074717218@qq.com \
git commit -m "<type>: <简明中文描述>"
```

### 第 4 步：推送并核验

```bash
GIT_TERMINAL_PROMPT=0 git push origin master
git log -n 2 --format="%h %an <%ae> %s"
```

提交后核验最近一次 commit 的作者确为 `vv_ciki <1074717218@qq.com>`，并向用户简明汇报：提交 hash、提交信息、包含的主要文件以及推送状态。

---

## 四、常见异常处理

1. **远端有新提交导致 push 被拒（non-fast-forward）**：
   - 先执行 `GIT_TERMINAL_PROMPT=0 git fetch origin` 查看远端提交差异，再按情况 `git pull --rebase origin master`；若出现冲突，**立即暂停**并向用户说明冲突文件，不强推（严禁未经用户明确指示执行 `git push --force`）。
2. **推送鉴权失败（403 / Authentication failed / Repository not found）**：
   - 先检查 `git config --list --local` 中 `credential.helper` 是否正确指向 `credentials.everrealm.json`；
   - 若本机钥匙串干扰或绑定丢失，使用仓库绑定脚本重新绑定凭据（勿把 token 写入任何命令行或文件）；若 token 已过期，提示用户更新 `credentials.everrealm.json`。
3. **默认按主题分批提交（强制默认策略）**：
   - 凡一次推送包含多类变更（如策划/输入文档、导表产物、索引/Skill 同步、业务代码等），**一律默认按逻辑主题拆分为多个小而清晰的提交**（例如：`docs:` / `feat:` / `chore:` 分开），严禁混杂打包成单个大提交；用户后续只需说 `commit & push` 即可，无需重复强调「按主题分批」。
