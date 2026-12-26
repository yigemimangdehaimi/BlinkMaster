# Altium Designer 实时脚本桥（`BlinkMaster_AD_Bridge`）

点灯大师通过 Altium Designer 原生单实例命令通道与已打开的 `X2.exe` 协同：

```powershell
X2.exe -RScriptingSystem:RunScript(ProjectName="<path>\BlinkMaster_AD_Bridge.PrjScr"|ProcName="BlinkMasterDispatch")
```

- 不会在未经确认时冷启动庞大的 Altium 进程。
- 每次调用均在 `%LOCALAPPDATA%\BlinkMaster\eda_ipc\` 生成纯英文 ASCII 的 `ad_cmd.json` 与定制化 `BlinkMaster_<action>.pas` 脚本（内嵌当前 M3 选型立创 `C` 编号、嘉立创 `7628` 阻抗规则与 `.ioc` 冲突网络）。
