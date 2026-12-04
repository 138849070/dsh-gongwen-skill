# _raw

`extract_corpus.py` 的中间产物：从 docx/pdf/txt/md 提取的**纯文本范文**与 `_manifest.json`。

- 命名：`<序号>-<原文件名>.txt`
- 四件套蒸馏完成后，_raw 只作回查用途，可手动清理
- ⚠ 范文原文在此目录是明文，**不会**随项目仓库上传（.gitignore 排除），但也不要把它放进任何同步盘/公共目录
