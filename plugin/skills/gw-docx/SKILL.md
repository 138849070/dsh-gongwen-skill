---
name: gw-docx
description: 在 Word 里实时写公文、导出 docx、按 GB/T 9704 排版。Use when the author asks 打开Word写、边写边看、导出Word、生成docx、排版、正式文件、可打印版。
---

# 公文 Word 实时写作与导出
默认用「实时写入 Word」：打开一个可见的 Word 窗口，把标题、正文、落款一段一段写进去，用户能直接看着它怎么写。用户明确说「不要开窗口」「后台导出」时才用静默导出。

## 〇、先扫描本机用哪个引擎

每次新会话第一次写 Word 前，先运行：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File `
  "{{PLUGIN_DIR}}\scripts\detect_word_engine.ps1"
```

看输出的 `recommendation`：
- `office`：用 Microsoft Office 的 `Word.Application`。
- `wps`：用 WPS 的 `KWPS.Application`，脚本加 `-Engine wps`。
- `none`：没有 Word 引擎，改用 `md2docx.py` 或提示用户安装。

本机若同时装了 Office 和 WPS，默认用 Office，因为 `Word.Application` 直接指向 `WINWORD.EXE`；WPS 只是 `.docx` 默认双击程序，不影响脚本。

## 一、实时写入 Word（默认）

### 1. 先确认五件事

1. 标题
2. 主送机关（没有就不写）
3. 正文（纯文本，不要 Markdown 表格）
4. 落款单位
5. 成文日期

缺的标 `[待补]`，不要编。

### 2. 生成 Word 计划文件

在 `{{WORKSPACE}}\成稿\` 下建一个 `.word.json`，结构如下：

```json
{
  "blocks": [
    { "type": "title", "text": "关于开展冬季安全生产检查的通知" },
    { "type": "recipient", "text": "各科室：" },
    { "type": "body", "text": "为切实做好冬季安全生产工作，现就有关事项通知如下。" },
    { "type": "h1", "text": "一、检查时间" },
    { "type": "body", "text": "2026年12月10日至12月20日。" },
    { "type": "h2", "text": "（一）自查阶段" },
    { "type": "body", "text": "12月10日至15日，各科室开展自查。" },
    { "type": "h1", "text": "二、工作要求" },
    { "type": "body", "text": "请各科室高度重视，认真组织，确保检查取得实效。" },
    { "type": "signature", "text": "XX市XX局" },
    { "type": "date", "text": "2026年12月4日" }
  ]
}
```

block 类型：`title`、`recipient`、`h1`、`h2`、`h3`、`body`、`signature`、`date`。正文里的「一、」「（一）」「1.」「（1）」必须拆成对应 block，不要一股脑塞进 `body`。

### 3. 运行实时写入脚本

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -STA -File `
  "{{PLUGIN_DIR}}\scripts\word_live.ps1" `
  -Plan "{{WORKSPACE}}\成稿\20261204-通知-冬季安全生产检查.word.json" `
  -Out "{{WORKSPACE}}\成稿\20261204-通知-冬季安全生产检查.docx" `
  -DelayMs 180 `
  -Engine auto
```

运行后 Word 窗口会自动打开，按段写入；写完后文档保持打开，用户可以马上看、改、另存。

### 4. 写完后

1. 确认 `Out` 文件存在且大小大于 0。
2. 对用户说：「Word 已经打开，正文写到第几段；文字稿也留在 `成稿\`」。
3. 如果用户要改，直接在 Word 里改，或让主笔改 JSON 后重新生成一个新文件；不要覆盖用户手动改过的版本。

## 二、静默导出（用户不要窗口时）

用 DSH 自带 Python 的 `md2docx.py`，输入 `.txt` 或 `.md`：

```powershell
& "{{DSH_HOME}}\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe" `
  "{{PLUGIN_DIR}}\scripts\md2docx.py" `
  --in "{{WORKSPACE}}\成稿\20261204-通知-冬季安全生产检查.md" `
  --out "{{WORKSPACE}}\成稿\20261204-通知-冬季安全生产检查.docx" `
  --title "关于开展冬季安全生产检查的通知" `
  --recipient "各科室" `
  --signature "XX市XX局" `
  --date "2026年12月4日"
```

## 三、版式

- A4，页边距上 3.7cm、下 3.5cm、左 2.8cm、右 2.6cm
- 标题：二号小标宋，居中
- 正文：三号仿宋_GB2312，固定行距 28 磅，首行缩进 2 字符
- 一级标题：三号黑体；二级标题：三号楷体_GB2312；三级标题：三号仿宋加粗
- 页码：页脚居中「— 1 —」
- 主送机关顶格；落款、日期右对齐

## 四、检查与交付

1. 实时模式：确认 Word 窗口已打开、文档有内容；静默模式：确认输出文件存在且大小大于 0。
2. 对用户说清楚：文件路径、页数/字数（能读到的话）、还有哪些 `[待补]`。
3. 如果用户单位有红头纸、版记、发文机关标志或特殊字体，告诉用户「脚本只做基本版式，红头/版记需要用单位 Word 模板套」。
4. 不要擅自改单位规定的字号；需要改字体时用 `md2docx.py --body-font` / `--title-font`。

## 五、边界

- 不把 `.docx` 当成最终签发件；最终版式和红头由单位 OA/Word 模板确认。
- 不修改用户原始范文；只在 `成稿\` 下生成新文件。
- 如果 Word COM 报错（未安装 Word、权限被拦），先给出完整报错，再自动改用静默导出，不要假装 Word 已打开。
