# 工程交接与后续开发指南（Handoff）

> 更新日期：2026-12-27｜当前里程碑：**v1.5.6（M1–M5.6 全通 + 模块化子包与 Pydantic v2 契约加固 + ≤500 行门禁，13/13 自检通过，15 个 MCP 工具）**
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
| `app/settings_manager.py` | 统一 VS Code 风格设置引擎（`settings.json`）：编辑器、工作台、AI 采样/轮数/提示词/技能开关、串口与 UDP 转发、工具链路径覆盖，内置密钥剥离护栏 |
| `app/mcu_devops.py` | GCC 编译语法检查/诊断解析、`.map` Flash/RAM 解析、`flash_lock()` 烧录包装、`addr2line` + Cortex-M `CFSR/HFSR/BFAR` 中文位域解码 |
| `app/sim_eda.py` | `ctypes` 内存直调 `libngspice-0.dll`（RC 阶跃/Buck LC）、嘉立创 `7628/3313/2L-1.6mm` 阻抗与温升计算、`.ioc` ↔ 网表交叉审查 + Altium `DelphiScript` 生成 |
| `app/orchestrator.py` | 五角色战队（Lead/Firmware/Hardware/Triage/Vision）、完整 `SKILL.md` 注入、`@` 引用解析、`HardwareBlackboard`、零 Key 本地闭环 & 真·多轮 OpenAI `tool_calls` SSE 流式引擎（含 `Vision` 多模态自动降级） |
| `app/server.py` | FastAPI 全路由 + `/api/v1/squad/chat/stream`（SSE）+ `/api/v1/squad/blackboard` + `/api/v1/serial/guardrail` + `/api/v1/ide/snapshots*` + `/ws/stream` + `/captures` + `ui_dist` 托管 |

### 前端 UI（`ui/src/`）

- `App.tsx`：VS Code Dark Modern 五区布局壳、WebSocket 波形流、全局状态与通知。
- `components/MonacoEditorPane.tsx`：100% 离线 `monaco-editor`（本地 `editor.worker` + `json.worker`）+ `createDiffEditor` 红绿审批 + `HardFault` 行高亮 + `↶ 回滚快照`。
- `components/OscilloscopePane.tsx`：`uPlot` 实时波形示波器、串口指令栏、AI 激励抓数按钮、KPI 卡片与诊断 PNG 预览弹窗。
- `components/LeftSidebar.tsx`：6 个活动栏面板（Keil/物理树 + 符号大纲、搜索、MCU 工具、SPICE/叠层/EDA 审查、MCP 接口中心含 HTTP/Stdio 双配置与最近调用流、环境体检）。
- `components/RightAgentCockpit.tsx`：五角色切换胶囊、精简模型/加密凭据状态条（一键跳转统一设置中心）、`HardwareBlackboard` 共享黑板抽屉、AI 实验激励护栏/解除急停、`@` 上下文引用 chips、SSE 流式思考/工具调用卡片与 Diff/故障跳转/KPI 同步按钮。
- `components/SettingsEditorPane.tsx`：对标 `microsoft/vscode` `settingsEditor2.ts` 的统一设置编辑器标签页（`tocTree` 分类、`@modified` 搜索、离线 Monaco JSON 切换、中转站预设与 `/models` 探针、五角色模型/专属密钥/提示词矩阵、自定义 `SKILL.md` 管理及 MCP 复制卡片）。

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

## 三、v3.0 里程碑路线图（详见 `docs/04-点灯大师_软硬协同与需求选型架构升级计划_v3.0.md`）

- [x] **M2（多模型真 Tool-Calling 协同）**：已完成 `app/orchestrator.py` 标准 `tools` 多轮 `tool_calls` 自动执行闭环、SSE `/api/v1/squad/chat/stream` 流式推送、五角色独立模型 ID 配置、`app/secret_store.py` Windows 凭据管理器/DPAPI 双层加密存储、`HardwareBlackboard`、`@` 引用、`MCP resources/prompts` 与 HTTP/Stdio 双配置、实验护栏开关及 `.bak` 快照回滚；独立 EXE 7/7 `--self-test` 已通过。
- [x] **M2.5（VS Code 源码级交互体验升级）**：已完成可拖拽 `Sash` 分割条 + 折叠持久化（`Ctrl+B`/`Ctrl+J`/`Ctrl+Alt+B`）、`QuickInputModal`（`Ctrl+P` / `@` / `>` 命令面板）、集成 `TerminalPane`、打开任意本地工程文件夹（原生对话框 + 浏览器回退模态）、多文件 `Working Set` 批量审批、Monaco GCC 编译波浪线，并修复冻结版路径命中 `dist/` 导致 `SKIP_DIRS` 误过滤的问题。
- [x] **M3（需求拆解与元器件选型对话框）**：已完成 `app/req_bom_advisor.py`（真实立创 `Cxxxxx` 基础库目录、引导式需求拆解、电源树/叠层、防冲突 MCU 引脚预算）、双栏 `RequirementWizardModal.tsx`、2 个新 MCP 工具（`arch_decompose_and_select_bom` / `arch_commit_hardware_spec`，总计 **11 工具**）以及一键导出 `Hardware/BOM_JLCPCB_SMT.csv`、`Hardware/hardware_spec.json` 与 `User/board_pinmux.h` Diff 补丁；独立 EXE 9/9 `--self-test` 已通过。
- [x] **M4（软件侧：编译诊断 + 烧录 + `Run & Debug`）**：已完成 `pyelftools` `.elf`/`.map` Flash/RAM 解析与内存条、`flash_lock()` 分步烧录进度条、`pyOCD`/虚拟目标无停机 `Live Watch` 读写、`CMSIS-SVD` 中文位域解码（内置 + 本地 `STM32F407.svd`）及 `Run & Debug` 侧边栏（新增 `mcu_live_watch`、`mcu_inspect_svd`）。
- [x] **M5（硬件侧：外部嘉立创 EDA Pro & Altium Designer 实时桥）**：已完成 `eda_plugins/jlceda_bridge/`（自动打包 `.eext` + `/ws/eda/jlceda` WebSocket JSON-RPC 网关）、`eda_plugins/altium_bridge/`（`X2.exe -RScriptingSystem:RunScript` 进程桥与定制 `.pas` 生成）、`app/eda_bridge.py` 及 `libngspice-0.dll` 批量阻容 `Sweep` 暗黑对比图（新增 `sim_run_spice_sweep`、`eda_external_bridge`，总计 **15 工具**）；独立 EXE 11/11 `--self-test` 已通过。
- [x] **M5.5（统一 VS Code 设置中心与工作台 UI 优化）**：已完成 `app/settings_manager.py`、`SettingsEditorPane.tsx`（GUI + 离线 Monaco JSON 双模、中转站 `/models` 探针与自定义 `SKILL.md` 管理）、`MonacoEditorPane.tsx` 面包屑符号导航与实时配置同步、`RightAgentCockpit` 精简联动、状态栏快捷跳转，并将 `env_manager.py` 工具链探测优化为单遍 `os.walk`（补齐 `stdin=DEVNULL`）；12/12 `--self-test` 已通过。
- [x] **M5.6（全量模块化架构拆解与 Pydantic v2 强类型契约）**：已完成前后端全部超长文件拆解（`app/contracts.py`、`app/core_container.py`、`app/routers/`、`app/squad/`、`app/ide/`、`app/arch/`、`app/mcu/`、`app/selftest/`、`app/ai_bridge/tool_schemas.py`、`ui/src/api/client.ts`、`ui/src/hooks/useWorkbenchLayout.ts`、`ui/src/components/{settings,sidebar,cockpit,workbench}/`），全仓 70 个 `.py`/`.ts`/`.tsx` 文件最大物理行数 `464` 行（门禁 `≤ 500` 行），通过 **13/13** 自检。
- [x] **M5.7 / M5.8（需求拆解工作台 v2.0 + 直连立创商城/嘉立创 SMT 实时搜索与筛选）**：升级为全宽标签页（`ARCH_TAB_PATH = '__arch_wizard__'`，`Ctrl+Shift+A`），修复 `FOC ADC`/`RS485 USART2` `PA2` 冲突并生成可编译 HAL `GPIOx`/`GPIO_PIN_n` `board_pinmux.h`；新增 `app/arch/lcsc_live_client.py` 融合 `pro.lceda.cn/api/eda/product/search`（RMB 阶梯价、库存、Datasheet）与 `jlcpcb.com/.../selectSmtComponentList/v2`（服务端基础库/扩展库/库存筛选）及 `jlceda_bridge` `search_device` RPC；新增第 **16** 个 MCP 工具 `lcsc_search_components`、`POST /api/v1/arch/lcsc/search`、`POST /api/v1/arch/bom/refresh_live` 与 `ArchLcscLiveSearchPane.tsx`；全仓 `79` 个源码文件均 `≤ 500` 行（最大 `480` 行），`点灯大师.exe`（`25.08 MB` / `247.02 MB`）冻结态 **13/13** 通过（`lcsc_live_online: true`）。
- [ ] **M6（依赖管家下载中心与双形态发布）**：在 `env_manager.py` 中实现带进度条与 SHA-256 校验的便携工具链下载器（`arm-gnu-toolchain`、`openocd`、`clangd`、`stm32-svd-pack`）；编写 `packaging/installer.iss`（Inno Setup 6），产出绿色便携版 `.zip` 并发布 GitHub Release。

## 四、验收命令

```powershell
# 1. 环境体检
& "<venv>\Scripts\python.exe" scripts\env_doctor.py

# 2. 独立 EXE 全链路自检（输出写入 _blinkmaster_data\selftest_report.json）
Start-Process -FilePath "dist\BlinkMaster\点灯大师.exe" -ArgumentList "--self-test" -Wait -PassThru
```
