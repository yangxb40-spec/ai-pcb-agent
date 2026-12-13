# R07-EXP-01｜复现与边界

在内层 `source/` 目录使用现有 Windows Python；不得安装或升级任何组件。所有输出目录必须为全新目录。

```powershell
python -m unittest discover -s tests -v
```

预期：152/152、退出 0。测试中的 FakeAdapter/MockProvider 只用于离线逻辑，不是实际 KiCad 或模型证据。

将 `$REQUEST` 指向交付中的双 LED UTF-8 文本，`$KICAD` 指向已准入 KiCad 10.0.8 `share/kicad`，`$CLI` 指向同版本 `bin/kicad-cli.exe`：

```powershell
python -m pcb_agent design --request $REQUEST --approve-r07-experiment `
  --library $KICAD --cli $CLI --output-dir <NEW-DIRECTORY> --export
```

真实 KiCad 操作各自不超过 120 秒。没有获批 PDF 转换器时，15 项 KiCad 输出完成后预期整体 `BLOCKED/2`，诊断 `DERIVED_PREVIEWS_BLOCKED`；不得把两个缺失派生 PNG 称为通过。`--approve-r07-experiment` 只批准本实验，不批准任何模型。CLI 没有模型调用入口。

错误网络复测：

```powershell
python -m pcb_agent design --request $REQUEST --approve-r07-experiment `
  --library $KICAD --cli $CLI --project-dir <ISOLATED-WRONG-NET-PROJECT> `
  --output-dir <ANOTHER-NEW-DIRECTORY> --export
```

预期：真实 DRC＋parity 退出 5，工作流 `FAIL/1`，无 exports。源工程只能读取，不能修改；正向与负例输出必须隔离。

原始命令、stdout/stderr、退出码、报告、依赖和输出绑定在内层 `evidence/`。路径仅用于原宿主追溯；复现时须显式选择同一可信工具，不执行交付中的任意模型文本或未知命令。
