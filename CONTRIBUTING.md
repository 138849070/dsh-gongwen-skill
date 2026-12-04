# CONTRIBUTING

欢迎贡献。这是一个公文写作助手项目，贡献前请先理解它的两个核心约束。

## 约束一：这里没有、也不会有真实公文数据

本项目的一切示例、模板、风格卡都是**虚构**的。真实公文、范文库、蒸馏产物、
单位名称、文号、人名一律不进仓库——即使你觉得它只是「无害的范文」。

**PR 里出现真实公文数据会被直接关闭。** 请先自查：

```bash
git diff --staged | grep -nE "机密|秘密|绝密|〔20[0-9][0-9]〕"
```

## 约束二：技能文件是运行时契约

`plugin\skills\gw-*\SKILL.md` 不是普通文档，是 agent 运行时读取的指令文件：

- frontmatter 的 `name` / `description` 必须保持稳定（`description` 是路由依据）；
- 改 SKILL.md 时，先跑一遍真实任务确认 agent 能按新指令走通；
- 文中的行号引用（如「读 `_目录.md` 第 20–60 行」）要和对应工具的输出对得上。

## 贡献方向（按优先级）

1. **gw_lint.py 加规则**：v1 已有 8 条（占位符/涉密/文号/标题句读/层级/重复段/AI 味/个人信息）。
   加新规则的要求：零第三方依赖（Python 3.10+ 标准库），`--json` 机器可读输出，退出码 0/1，
   并在 `examples\01-通知全流程\4-成稿.md` 上跑一遍确认零误报。
2. **多版式 Word**：红头文件版头、会议纪要版式、信函版式（word_live.ps1 扩展 layout profile）。
3. **文种支持**：新增文种时同步更新 gw-write 的文种速查表和 gw-format 的版式表。
4. **评测集**：虚构样本 + 评分脚本，用于回归测试（红线规则绝不能回归）。
5. **文档勘误**：README / 对比分析 / examples。

## 提交规范

- commit message：`技能名: 动作` 或 `docs: 动作`，如 `gw-docx: 增加 WPS 引擎回退`。
- 一个 PR 一个主题，不混重构与功能。
- 新增文件一律 UTF-8；`.ps1` 含中文必须 UTF-8 **BOM**（这是踩过的坑）。

## 本地验证

```bash
# 语法检查
python -m py_compile plugin/scripts/*.py
pwsh -NoProfile -Command "[void][System.Management.Automation.Language.Parser]::ParseFile('plugin/scripts/word_live.ps1', [ref]$null, [ref]$null); 'ok'"

# 隐私自查（应当零匹配）
grep -rniE "机密|秘密|绝密|〔20[0-9][0-9]〕" plugin/ examples/ workspace-template/
```

## 许可

提交即同意以 MIT 许可（见 LICENSE）授权你的贡献。
