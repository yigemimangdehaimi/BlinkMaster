# 工程交接与后续开发指南（Handoff）

> 更新日期：2026-12-25｜当前里程碑：**v1.1（M1 + M2 全通 + 独立 EXE 7/7 冻结自检验证通过）**
> 开源备份仓库：`https://github.com/yigemimangdehaimi/BlinkMaster`（`main` 分支，MIT 协议｜**铁律：每完成并自检通过一项功能立即 `git add .` + `git commit` + 运行 `scripts\github_sync.py` 同步推送至 GitHub**）

## 一、核心模块清单

### 后端微内核（`app/`）

| 文件 | 核心职责 |
| :--- | :--- |
| `app/main.py` | 入口：正常桌面窗（`pywebview` Edge WebView2）、`--mcp-stdio` 代理、`--self-test` 自检（写 `selftest_report.json`）、单实例互斥量、后台 `uvicorn`（`log_config=None`） |
| `app/paths.py` | 兼容开发态/PyInstaller 冻结态路径解析；强制纯英文 ASCII 可写 `USER_DATA_DIR` |
| `app/env_manager.py` | 扫描本机 `STM32CubeIDE`、`JLCEDA Pro`、`Altium Designer`、`ngspice`、`WebView2` 与便携下载目录清单 |
| `app/code_ide.py` | Keil `.uvprojx` 逻辑分组解析、物理文件树、`charset_normalizer` `GBK/UTF-8` 无损读写（含 `.bak` 快照列表与一键回滚）、`tree-sitter-c/cpp` 符号大纲、正则搜索、Diff 补丁暂存与 Accept/Reject |
| `app/serial_hub.py` | 真实 COM 口 + 内置 `SIM-STM32-FOC` 虚拟电机（200 Hz 阶跃/纹波/故障注入）、`JustFloat`/`FireWater`/`binary_struct` C 结构体解析、15,000 点预触发环形缓冲、`.jsonl` 黑匣子、`flash_lock()`、`emergency_stop()` / `auto_experiment_allowed` 护栏 |
| `app/ai_bridge/analyzer.py` | `NumPy / SciPy / Matplotlib` 确定性量化分析：时域统计、阶跃超调/调节时间/稳态误差、FFT 主频与 SNR、暗黑双子图 `.png` + `.csv` 输出 |
| `app/ai_bridge/tools_registry.py` | 统一暴露 **9 个 AI 工具**（含 OpenAI `tools` Schema 转换、调用耗时与摘要日志 `tool_call_log`、最新仿真/审查缓存） |
| `app/ai_bridge/mcp_protocol.py` | 标准 MCP JSON-RPC 2.0（`initialize` / `ping` / `tools/*` / `resources/*` / `prompts/*`）及 `--mcp-stdio` 代理 |
| `app/secret_store.py` | Windows 双层原生加密凭据库：`win32cred` 凭据管理器主用 + `win32crypt` DPAPI（`secrets.dpapi.json`）自动回退，磁盘配置零明文 |
| `app/mcu_devops.py` | GCC 编译语法检查/诊断解析、`.map` Flash/RAM 解析、`flash_lock()` 烧录包装、`addr2line` + Cortex-M `CFSR/HFSR/BFAR` 中文位域解码 |
| `app/sim_eda.py` | `ctypes` 内存直调 `libngspice-0.dll`（RC 阶跃/Buck LC）、嘉立创 `7628/3313/2L-1.6mm` 阻抗与温升计算、`.ioc` ↔ 网表交叉审查 + Altium `DelphiScript` 生成 |
| `app/orchestrator.py` | 五角色战队（Lead/Firmware/Hardware/Triage/Vision）、完整 `SKILL.md` 注入、`@` 引用解析、`HardwareBlackboard`、零 Key 本地闭环 & 真·多轮 OpenAI `tool_calls` SSE 流式引擎（含 `Vision` 多模态自动降级） |
| `app/server.py` | FastAPI 全路由 + `/api/v1/squad/chat/stream`（SSE）+ `/api/v1/squad/blackboard` + `/api/v1/serial/guardrail` + `/api/v1/ide/snapshots*` + `/ws/stream` + `/captures` + `ui_dist` 托管 |

### 前端 UI（`ui/src/`）

- `App.tsx`：VS Code Dark Modern 五区布局壳、WebSocket 波形流、全局状态与通知。
- `components/MonacoEditorPane.tsx`：100% 离线 `monaco-editor`（本地 `editor.worker` + `json.worker`）+ `createDiffEditor` 红绿审批 + `HardFault` 行高亮 + `↶ 回滚快照`。
- `components/OscilloscopePane.tsx`：`uPlot` 实时波形示波器、串口指令栏、AI 激励抓数按钮、KPI 卡片与诊断 PNG 预览弹窗。
- `components/LeftSidebar.tsx`：6 个活动栏面板（Keil/物理树 + 符号大纲、搜索、MCU 工具、SPICE/叠层/EDA 审查、MCP 接口中心含 HTTP/Stdio 双配置与最近调用流、环境体检）。
- `components/RightAgentCockpit.tsx`：五角色切换胶囊、加密凭据与独立模型配置面板、`HardwareBlackboard` 共享黑板抽屉、AI 实验激励护栏/解除急停、`@` 上下文引用 chips、SSE 流式思考/工具调用卡片与 Diff/故障跳转/KPI 同步按钮。

## 二、已暴露的 9 个 AI 工具（REST `/api/v1/ai/tools/call` & MCP `POST /mcp`）

1. `telemetry_capture_waveform` — 定长 / 条件触发（含 `pre_trigger_ms`）/ 激励-响应抓数 + SciPy 分析
2. `telemetry_query_serial_logs` — 检索 `.jsonl` 黑匣子日志（支持正则与级别筛选）
3. `telemetry_analyze_last` — 读取最近一次分析快照
4. `ide_get_project_snapshot` — 读取当前 MCU、目标名、打开文件、报错与待审补丁
5. `ide_read_or_search_code` — 无乱码读代码（含 `GBK` 与 `tree-sitter` 符号）或跨文件搜索
6. `ide_propose_code_patch` — 向 Monaco DiffEditor 提交红绿审批补丁
7. `mcu_build_or_decode_fault` — 编译检查或 `HardFault`（`PC/LR/CFSR/HFSR/BFAR`）源码定界
8. `sim_run_spice_or_stackup` — `libngspice-0.dll` 瞬态仿真或嘉立创叠层阻抗计算
9. `eda_audit_ioc_netlist` — `.ioc` ↔ 网表防呆审查 + Altium `DelphiScript` 生成

## 三、M2 → M5 后续开发建议清单

- [x] **M2（多模型真 Tool-Calling 协同）**：已完成 `app/orchestrator.py` 标准 `tools` 多轮 `tool_calls` 自动执行闭环、SSE `/api/v1/squad/chat/stream` 流式推送、五角色独立模型 ID 配置、`app/secret_store.py` Windows 凭据管理器/DPAPI 双层加密存储、`HardwareBlackboard`、`@` 引用、`MCP resources/prompts` 与 HTTP/Stdio 双配置、实验护栏开关及 `.bak` 快照回滚；独立 EXE 7/7 `--self-test` 已通过。
- [ ] **M2.5（编辑器增强）**：加入 `Ctrl+P` 快速文件跳转面板、`allotment` 可拖拽分割线、`xterm.js` 真实 ANSI 终端、打开本地任意工程文件夹原生对话框（`pywebview.create_file_dialog`）。
- [ ] **M3（真机调试与无停机抓数）**：接入 `pyOCD` CoreSight `AHB-AP` 后台读内存实现类 Keil `Live Watch` 实时曲线（配合 `pyelftools` `.elf` 全局变量地址解析）；接入 `OpenOCD` / `STM32_Programmer_CLI` 真机烧录日志流；接入 `watchfiles` 实时同步磁盘变更到文件树；渲染 GCC 编译报错波浪线到 Monaco Editor 与底部 Problems 面板。
- [ ] **M4（EDA 插件与扫参对比）**：在 `eda_plugins/jlceda_bridge/` 编写嘉立创 EDA Pro `.eext` 本地 WebSocket 扩展；扩展 `sim_eda.py` 支持阻容批量 Sweep 与波德图 AC 分析。
- [ ] **M5（分发与安装器）**：在 `env_manager.py` 中实现带进度条与 SHA-256 校验的便携工具链下载器（`arm-gnu-toolchain`、`openocd`、`clangd`、`stm32-svd-pack`）；编写 `packaging/installer.iss`（Inno Setup 6）生成向导式安装包，同时在 `build_release.ps1` 追加产出绿色便携版 `.zip`。

## 四、验收命令

```powershell
# 1. 环境体检
& "<venv>\Scripts\python.exe" scripts\env_doctor.py

# 2. 独立 EXE 全链路自检（输出写入 _blinkmaster_data\selftest_report.json）
Start-Process -FilePath "dist\BlinkMaster\点灯大师.exe" -ArgumentList "--self-test" -Wait -PassThru
```
