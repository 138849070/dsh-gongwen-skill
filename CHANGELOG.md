# CHANGELOG

本项目当前 **v0.2.23**。以下记录版本变更。

## [0.2.23] - 2027-01-03

### 修复
- 技能文档里「生成 `_目录.md`」的指令只给了脚本路径、没给解释器，按字面执行等于让 shell 直接跑 `.py` 文件；而 PATH 上的 `python` 常是应用商店占位存根（退出码 9009），一跑就废。两处指令补全了解释器绝对路径，并注明为何不能依赖 PATH 里的 `python`。
- 补充说明 `build_index.py` 不带 `--root` 时会自行定位工作区下的蒸馏库，只有换工作区才需要显式传 `--root`，避免每次都多传一个绝对路径。

### 说明
- 本次改动只涉及本地技能副本中的真实路径，公开版技能保持占位写法，未同步。版本号递增仅作本地包有改的记录。

## [0.2.22] - 2027-01-02

### 修复
- `plugin/scripts/build_index.py`：`HEAD_RE` 从 `#{2,3}` 放宽到 `#{1,3}`，索引同时收录 `#` / `##` / `###` 三级标题。四件套用 `#` 切「附N」「子类X」区块，旧版漏收 `#` 导致区块边界不参与切块，区块内 `##`/`###` 被合并、行号越界；实测讲话稿句式库从 45 条记录恢复到覆盖全部 203 个 `##` 与 34 个 `#` 区块，773 条记录逐一回查原文标题全部命中。
- `#` 级区块不再加 `└` 前缀，只缩进 `##`/`###`，层级一眼可分。

### 测试
- 新增 `plugin/scripts/test_build_index.py`（4 个用例）：`HEAD_RE` 三级收录、`scan()` 的 `#` 切块与结束行、生成目录的行号回查、空目录跳过。

## [0.2.21] - 2026-12-25

### 测试
- `plugin/scripts/test_gw_lint.py`：新增 1 个 `--banned` CLI 端到端用例（27→28 个），覆盖 BAN-001/BAN-002 的分级、自定义建议词、依据与文本输出。

## [0.2.20] - 2026-12-24

### 测试
- `plugin/scripts/test_gw_lint.py`：新增 1 个 `--baseline` CLI 端到端用例（26→27 个），覆盖 `baseline_used`、BSL-001/BSL-002 与文本基线提示。

## [0.2.19] - 2026-12-23

### 测试
- `plugin/scripts/test_gw_lint.py`：新增 1 个 `render()` 文本输出 golden 契约用例（25→26 个），逐字覆盖标题行、汇总行、基线提示、问题/建议/依据行与 notes 输出。

## [0.2.18] - 2026-12-22

### 测试
- `plugin/scripts/test_gw_lint.py`：新增 1 个 JSON 输出契约用例（24→25 个），覆盖 `--json` 顶层字段及 `summary`、`markers`、`issues`、`notes` 结构。

## [0.2.17] - 2026-12-21

### 测试
- `plugin/scripts/test_gw_lint.py`：新增 1 个 CLI 端到端用例（23→24 个），覆盖 `--mode release` 的 PLH-003 P2→P1 升级、P1 不改变退出码 0，以及 P0 退出码 1。

## [0.2.16] - 2026-12-20

### 测试
- `plugin/scripts/test_gw_lint.py`：新增 3 个用例（20→23 个），补齐 PLH-003、RES-002、STY-001、STY-002 的回归覆盖，25 个规则 ID 均有测试引用。

## [0.2.15] - 2026-12-19

### 测试
- `plugin/scripts/test_gw_lint.py`：新增 3 个用例（17→20 个），覆盖 DUP-001 相邻重复段、BAN-001/BAN-002 禁用词分级与建议、BSL-001/BSL-002 篇幅与句长基线。

## [0.2.14] - 2026-12-18

### 修复
- `plugin/scripts/gw_lint.py`：`rule_format` 的 FMT-002 标题句读与 FMT-003 半角标点改为只遍历正文区，不再把「起草说明/核稿清单」附属区里的示例标题和半角标点误报为正文问题。

### 测试
- `plugin/scripts/test_gw_lint.py`：新增 1 个用例（16→17 个），覆盖 `release` 态下起草说明里的示例标题句读与半角标点不触发 FMT-002/FMT-003。

## [0.2.13] - 2026-12-17

### 修复
- `plugin/scripts/gw_lint.py`：`rule_secret` 命中「内部资料/工作秘密」类 `SEC-002` 标记时补上匹配对象赋值，修复 `m.group(0)` 的 AttributeError 崩溃。
- `plugin/scripts/gw_lint.py`：`rule_privacy` 去掉手机号与身份证号之间的 `elif` 短路，同一行同时出现手机号和身份证号时同时报 `PRV-001` 与 `PRV-002`。

### 测试
- `plugin/scripts/test_gw_lint.py`：新增 3 个用例（13→16 个），覆盖 `SEC-001`/`SEC-002`、手机号与身份证号同处一行、`FMT-001`/`FMT-002` 圆括号发文字号与标题尾句读。

## [0.2.12] - 2026-12-16

### 修复
- `plugin/scripts/gw_lint.py`：给 `MOBILE` 手机号正则加数字边界，避免 18 位身份证号中的 11 位数字片段被误报为 `PRV-001`（P1）而漏掉 `PRV-002`（P0）。

### 测试
- `plugin/scripts/test_gw_lint.py`：新增 6 个用例（共 13 个），覆盖层级跳级、主送机关缺冒号与成文日期缺失、请示结语、手机号数字边界、身份证号 `PRV-002`、疑似实名 `PRV-003`。

## [0.2.11] - 2026-12-15

### 测试
- 新增 `plugin/scripts/test_gw_lint.py` 最小回归测试：覆盖文种推断、待补占位起草/定稿分级、正文待核实标记与核稿说明分界、免责声明残留、强评价同句证据、允许清单降级、定稿半角标点，共 7 个用例。

## [0.2.10] - 2026-12-14

### 测试
- 新增 `plugin/scripts/test_md2docx.py` 最小回归测试：覆盖普通首行标题、显式 `--title` 与正文首行同名去重、`##` 至 `######` Markdown 标题识别及正文标题标记清理，共 4 个用例。

## [0.2.9] - 2026-12-13

### 修复
- `plugin/scripts/md2docx.py`：未显式传入 `--title` 时，支持识别 `##` 到 `######` 的 Markdown 标题作为文档标题；此前只有一级 `#` 标题会被去除标记，二至六级标题会把 `##` 等符号原样写进 Word。

## [0.2.8] - 2026-12-12

### 修复
- `plugin/scripts/md2docx.py`：显式传入 `--title` 且正文首行也是同一标题时自动跳过首行，避免导出 Word 标题重复；统一去除 `#` 到 `######` 的 Markdown 标题标记。

## [0.2.7] - 2026-12-11

### 修复
- `plugin/scripts/extract_corpus.py`：`workspace_root()` 增加当前目录检测；未设置 `GONGWEN_WORKSPACE` 时，若当前目录下存在 `范文库` 或 `蒸馏库` 则直接使用该目录，避免默认落到 `~/Documents/公文写作`。

### 文档
- `workspace-template/使用说明.md`：补充脚本工作区自动识别说明。

### 安全
- `plugin/config.example.json`、`plugin/scripts/*.py`：示例路径统一改为 `<WORKSPACE>`、`<DSH_HOME>` 占位符。

## [0.2.6] - 2026-12-10

### 修复
- `plugin/scripts/build_index.py`：`--baseline` 在仅能从风格卡降级提取、缺少 `sent_len` 字段时，命令行汇总输出不再因 `KeyError` 中断；缺失句长显示为 `-`。

## [0.2.5] - 2026-12-09

### 修复
- `plugin/scripts/build_index.py`：`workspace_root()` 增加当前目录检测；未设置 `GONGWEN_WORKSPACE` 时，若当前目录下存在 `蒸馏库` 则直接使用该目录，避免默认落到 `~/Documents/公文写作`。
- `plugin/skills/gw-corpus/SKILL.md`、`plugin/skills/gw-write/SKILL.md`：生成 `_目录.md` 的命令改为 `{{PLUGIN_DIR}}\scripts\build_index.py`，避免用户工作区没有 `scripts` 目录时执行失败。
- `plugin/skills/gw-polish/SKILL.md`：修正重复的「三、改稿步骤」并顺延后续章节编号，同时统一「待核实」占位写法。

## [0.2.4] - 2026-12-08

### 修复
- `plugin/scripts/build_index.py`：修正基线 JSON 结构注释中 `sent_len.p90` 的键名笔误（`{}p90` → `p90`）。
- `plugin/skills/gw-distill/SKILL.md`：批量提取与目录重建命令统一指向安装后的 `{{PLUGIN_DIR}}\scripts`，避免在用户工作区按相对路径找不到脚本。
- `plugin/skills/gw-review/SKILL.md`：`--baseline` 示例改为 `{{WORKSPACE}}\蒸馏库\baseline.json`，与实际蒸馏库路径一致。

## [0.2.3] - 2026-12-07

### 修复
- `plugin/scripts/gw_lint.py`：补充「发言稿」「工作汇报／汇报」标题尾词映射，避免上述标题被误判为「其他」。
- `plugin/skills/gw-review/SKILL.md`：机检命令改用 DSH 自带 Python 与占位符脚本路径，避免在非仓库根目录执行失败。

## [0.2.2] - 2026-12-06

### 修复
- `plugin/skills/gw-distill/SKILL.md`、`plugin/skills/gw-write/SKILL.md`：移除 UTF-8 BOM，避免严格 frontmatter 解析失败。
- `plugin/skills/gw-distill/SKILL.md`：第六节补充运行 `scripts/build_index.py` 重建文种 `_目录.md` 的提醒，并说明 `--baseline` 用法。
- `workspace-template/使用说明.md`：脚本清单补齐 `build_index.py`、`gw_lint.py`、`detect_word_engine.ps1`。

## [0.2.1] - 2026-12-05

### 修复
- `plugin/scripts/gw_lint.py`：修复文种推断。跳过文件头 HTML 注释、支持副标题行，补充「讲课稿／讲课／主持词」映射，解决带文件头注释的讲课稿被误判为「其他」的问题。
- `plugin/skills/gw-review/SKILL.md`：修正 `【待补】` 后缺失的收尾反引号。

### 维护
- 新增 `docs/维护日志/`：按日记录公开维护日志，日志编号格式为 `vX.Y.Z-YYYY-MM-DD`。

## [0.2.0] - 2026-12-05

### 项目形态
- 以 `plugin\`（DSH preset 包）+ `plugin\skills\`（通用技能包）双形态开源：
  同一套技能文件同时服务 DSH 宿主与 Claude Code 等其他宿主。
- 新增 `install.ps1` / `install.sh` / `uninstall.ps1`：占位符替换式安装，
  写入 `config.json`，不改动原始技能文件。
- 新增 `workspace-template\`：工作区模板（写作档案、总索引模板、隐私提示）。

### 技能与脚本（对标 dyz-gongwen-skills 吸收）
- `gw_lint.py` 升级 v2：P0/P1/P2 三级 + 规则 ID 体系（PLH/SEC/RES/FMT/STR/ELM/STY/EVD/
  PRV/DUP/BAN/BSL 十二类）；文种感知（标题尾词推断 23 文种，按文种启用规则——
  报告类查评价证据、请示查结语、通知通报查主送冒号）；【起草说明/核稿清单/改动说明】
  分界（附属区不跑正文规则）；EVD-001 强评价同句无数字证据即报；姓名遮蔽识别
  （某/×/＊豁免，职务称谓误报豁免）；`--banned` 本单位禁用词表、`--allow` 制度白名单、
  `--checks` 类别过滤、`--json` 机器可读输出。
- `build_index.py` 新增 `--baseline`：从蒸馏库统计篇幅/句长/强制词密度 P10–P90，
  生成 `baseline.json`；`gw_lint.py --baseline` 对照提示（BSL-001 篇幅、BSL-002 句长、
  STY-002 强制词阈值改用本单位 P90）——基线来自用户自己的语料。
  原文语料缺失时自动降级：从各文种 `风格卡.md` 提取「平均字数 / 单句约 N—M 字」
  生成粗粒度基线（`source_mode: 风格卡引导`），提示往目录补原文后重跑。
- `gw-review` 新增第八查：越权行文 / 承诺可兑现 / 表态用词原样（同意/原则同意/暂缓
  不升格降格）/ 方案对台账。
- `gw-write` 新增：标题三套方案（标准式/简式/带限定式）、篇幅预算（讲话稿 ≈200 字/分钟、
  部署综合 ≤5000 字、专项 ≤4000 字）。
- `gw-distill` 新增第五节「成对蒸馏」：原稿 + 领导改后稿 → 改稿偏好卡（删了什么/加了什么/
  句式怎么改/结构怎么调/语气变化），只记重复 ≥2 次的规律。
- persona 更新：机检硬闸描述对齐 v2（P0/P1/P2、--baseline/--banned）；【待核实】不进正文，
  只进核稿清单；成稿后读改稿偏好卡自查。

### 示例
- 新增 `examples/02-AI稿体检/`：病文（13 类毛病全埋）→ 真实机检报告 → 修后稿逐条对照。
  修后稿 release 复检 P0/P1 清零（掩码占位为示例约定）。

### 修复（机检自测中发现）
- `（2026）5号` 被四级序号正则误判跳级 → 序号限 1–2 位数字。
- 「主要负责同志」被实名检测误报 → 职务称谓词豁免。
- 核稿清单里的【待核实】在 release 态被误报残留 → 待核实属正常交付形态，仅正文区报 PLH-002。
- FMT-001 发文字号改为只扫正文区，附属区教学引用不误伤。

### 文档
- README 重写：对比同类项目、两大差异化能力（蒸馏闭环 / Word 实时写作）、
  三种安装方式、技能地图、路线图。
- 新增 `docs\对比分析.md`：对标 OpenWrite 与 GitHub 同类项目的差距分析。
- 新增 `examples\01-通知全流程\`：蒸馏 → 起草 → Word 写出的端到端虚构示例。
- 新增 `llms.txt`、`CONTRIBUTING.md`。

### 隐私
- `.gitignore` 覆盖范文库正文、蒸馏产物、成稿、素材、成稿 docx。
- 全仓占位符化：`{{WORKSPACE}}` / `{{DSH_HOME}}` / `{{OUTPUT_DIR}}`，
  无任何真实单位名、文号、人名、路径。

## [0.1.0] - 2026-12-04（本机私有版）

- dsh-gongwen-preset 首个可用版本：preset + 11 技能 + 蒸馏/起草工作流。
- gw-docx：Word COM 实时逐段写入（GB/T 9704 版式）+ 静默导出双模式。
- word_live.ps1 / detect_word_engine.ps1 / md2docx.py / extract_corpus.py / build_index.py。
- 每日维护定时任务。

[0.2.1]: https://github.com/138849070/dsh-gongwen-skill/releases/tag/v0.2.1
[0.2.0]: https://github.com/138849070/dsh-gongwen-skill/releases/tag/v0.2.0
[0.1.0]: https://github.com/138849070/dsh-gongwen-skill/releases/tag/v0.1.0
