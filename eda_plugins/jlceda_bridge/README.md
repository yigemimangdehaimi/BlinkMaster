# 嘉立创 EDA 专业版桥接扩展（`blinkmaster-jlceda-bridge`）

1. 在点灯大师左侧 **SPICE / 叠层 / EDA 面板** 点击 **「下载嘉立创 .eext 插件」**（`GET /api/v1/eda/jlceda/eext`）。
2. 打开嘉立创 EDA 专业版：**高级 → 扩展管理器 → 导入**，选择 `blinkmaster-jlceda-bridge_v1.0.0.eext`。
3. 在已安装列表中勾选 **「允许外部交互」**，然后在原理图/PCB 顶部菜单点击 **点灯大师 → 连接点灯大师 WebSocket 桥**。

连接后，内置五角色 AI 战队与外部 MCP 客户端即可直接调用：
- `push_bom` / `place_lcsc_bom`：把选型对话框锁定的 `Cxxxxx` 元器件自动摆入原理图
- `get_netlist`：实时回传当前原理图网表供 `.ioc` / `board_pinmux.h` 交叉防呆
- `run_drc`：触发 PCB DRC 并把违规树回传给 AI 诊断
