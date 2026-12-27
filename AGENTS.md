# AGENTS.md — 点灯大师（BlinkMaster）工程开发与交接规则

> 本文件位于工程根目录，打开本文件夹继续开发时会自动注入 AI 上下文，确保零丢失衔接。

## 1. 项目概览与架构

- **产品名称**：**点灯大师**｜工程代号：`BlinkMaster`｜独立可执行文件：`dist\BlinkMaster\点灯大师.exe`
- **定位**：面向嵌入式软硬件工程师的独立 Windows 桌面 IDE + 多模型 AI 战队工作台，提供 **1:1 VS Code Dark Modern 五区工作台 UI + Keil `.uvprojx`/`GBK` 双模代码编辑 + 全串口/VOFA+ 示波器 + AI 自动抓数与 `SciPy` 量化分析开放接口（`MCP` + `OpenAPI`）+ `libngspice-0.dll` 仿真与嘉立创叠层阻抗/网表防呆审查**。
- **技术栈**：
  - 桌面壳层：`pywebview 6.2.1`（复用 Windows 原生 Edge WebView2 `159.x`）+ `PyInstaller 6.22.3`（`--onedir --windowed`，无需 C++/Rust 编译器）
  - 前端 UI：`Vite 5 + React 18.3 + TypeScript + Tailwind CSS 3 + monaco-editor 0.52.2（100% 离线本地 Worker）+ uPlot 1.6.31`
  - 后端微内核：`Python 3.13 + FastAPI + Uvicorn + WebSocket + NumPy/SciPy/Matplotlib + tree-sitter-c/cpp + charset_normalizer + pyserial + pyocd + libngspice-0.dll`

## 2. 目录结构

```text
BlinkMaster/
├── app/                     # 模块化 Python 后端微内核（每文件 ≤ 500 行 + Pydantic v2 契约 + 兼容门面）
│   ├── main.py              # 极简桌面入口 / --mcp-stdio / --self-test 调度
│   ├── server.py            # FastAPI 工厂、CORS 与离线 ui_dist 托管
│   ├── core_container.py    # BlinkMasterCore 依赖注入容器
│   ├── contracts.py         # Pydantic v2 强类型配置与 API 请求契约
│   ├── settings_manager.py  # 统一 settings.json 持久化与密钥剥离护栏
│   ├── routers/             # 5 个领域路由 (system_settings / ide_routes / serial_telemetry / mcu_eda_sim / ai_mcp_squad)
│   ├── squad/               # 5 角色战队 (orchestrator / roles_and_skills / context_and_relay / autopilot / openai_loop)
│   ├── ide/                 # 双模代码引擎 (engine / encoding_and_ast / patches_and_snapshots)
│   ├── arch/                # 需求拆解与立创实时 API 选型 (advisor / lcsc_catalog / lcsc_live_client / pinmux_planner / llm_refiner)
│   ├── mcu/                 # 编译/调试/SVD (service / elf_and_build / flash_and_watch / svd_catalog)
│   ├── ai_bridge/           # 开放取数网关 (analyzer / tool_schemas / tools_registry / mcp_protocol)
│   └── selftest/            # 13 项全链路自检包 (suite.py / arch_check.py 含 ≤ 500 行门禁)
├── ui/src/                  # 模块化 Vite + React + 100% 离线 Monaco + uPlot 前端（每文件 ≤ 500 行）
│   ├── api/client.ts        # 强类型 REST API 客户端封装
│   ├── hooks/               # useWorkbenchLayout.ts（Sash 拖拽、布局记忆与全局快捷键）
│   └── components/          # 拆分后的 settings/ · sidebar/ · cockpit/ · workbench/ 子目录与编辑器/示波器组件
├── toolchains/ngspice/      # 随工程内嵌的便携式 ngspice-47（18 个 DLL + 7 个 XSPICE .cm + spinit）
├── skills/                  # 默认随包内置嵌入式 SKILL.md 技能包（4 个）
├── demo_project/            # STM32F407_FOC_Demo（含真实 GBK 编码 User/main.c、.uvprojx、.ioc、缺陷网表）
├── assets/                  # logo.png 与多尺寸 blinkmaster.ico
├── packaging/               # BlinkMaster.spec / version_info.txt / generate_icon.py / build_release.ps1
├── scripts/                 # env_doctor.py / bootstrap_toolchains.py / setup_dev_env.ps1
├── docs/                    # 设计蓝图、早期初稿、交接指南、toolchain_manifest.json
├── dist/BlinkMaster/        # 已打包独立运行目录（含 点灯大师.exe，25.08 MB；总计 247.02 MB）
├── 启动点灯大师.cmd          # 一键启动已打包 EXE
├── 启动开发模式.cmd          # 一键启动开发态 app/main.py
└── requirements.txt         # Python 依赖清单
```

## 3. 本机已验证工程铁律（严禁踩坑）

1. **禁止裸调 `python` 或 `npm`**：Windows 上 `python` 可能命中微软商店占位符；PowerShell 下 `npm.ps1` 受执行策略拦截。必须显式使用 `.venv\Scripts\python.exe`（或本机已就绪 `d:\AI_workspace\BlinkMaster\embedded-agent-runtime\.venv\Scripts\python.exe`）与 `npm.cmd`。
   - 注：若 sibling `embedded-agent-runtime` 曾移动目录，`.venv\Scripts\pyinstaller.exe` 启动器可能失效，打包时统一走 `& $VenvPy -m PyInstaller`（已写入 `packaging/build_release.ps1`）。
2. **构建与装包必须指定工程内临时目录**：在受限环境下系统 `%LOCALAPPDATA%\Temp` / `pip\cache` 会触发 `Access denied`：
   - `npm.cmd run build` 前设置 `$env:TEMP` / `$env:TMP` 为 `.build_tmp`（已写入 `packaging/build_release.ps1`）。
   - `PyInstaller` 前设置 `$env:TEMP` / `$env:TMP` / `$env:PYINSTALLER_CONFIG_DIR` 为 `.pyi_tmp`。
   - `pip install` 前设置 `$env:PIP_CACHE_DIR` 为 `.pip_cache`（已写入 `scripts/setup_dev_env.ps1`）。
3. **Monaco Editor 100% 离线铁律**：禁止引入会请求 `cdn.jsdelivr.net` 的 `@monaco-editor/react`。必须保留 `ui/src/components/MonacoEditorPane.tsx` 中 Vite `?worker` 的本地导入（`editor.worker`、`json.worker`），构建后验证 `ui/dist/` 无外部 CDN 字符串。
4. **回环请求与无控制台窗口护栏**：
   - 本地 `127.0.0.1` 的 `httpx` 请求必须传 `trust_env=False`（防止系统代理拦截报错）。
   - `uvicorn.Config(...)` 必须保持 `log_config=None` 且 `server.install_signal_handlers = lambda: None`（否则 PyInstaller `--windowed` 或后台线程启动即崩）。
   - `_find_free_port(0)` 必须返回 `s.getsockname()[1]` 而非 `0`。
5. **`libngspice-0.dll` 与中文路径**：
   - 瞬态回调 `_on_data` 返回的节点向量名为 `"out"`（兼容匹配 `{"out", "v(out)"}`）。
   - 运行时用户数据目录 `USER_DATA_DIR` 必须为纯英文 ASCII 路径（`app/paths.py` 自动探测 `%LOCALAPPDATA%\BlinkMaster` 可写性，失败回退 `APP_ROOT\_blinkmaster_data`）。
6. **密钥安全**：严禁把任何真实 API Key（`sk-...`）写死在源码、文档或配置模板中。
7. **GitHub 持续开源备份铁律**：
   - 远端开源备份仓库：`https://github.com/yigemimangdehaimi/BlinkMaster`（主分支 `main`，MIT 协议）。
   - **每推进并自检通过一项功能或子里程碑**（确认 `git status` 无密钥、`*.dpapi.json`、`dist/`、`ui/dist/` 大体积产物混入，且 `--self-test` 通过后），**必须立即执行 `git add .` + `git commit -m "..."`，随后运行 `& "d:\AI_workspace\BlinkMaster\embedded-agent-runtime\.venv\Scripts\python.exe" scripts\github_sync.py` 推送至 GitHub（`origin main`）完成远端备份**，严禁积压多个功能不上传。
   - 同步脚本通过官方 GitHub CLI API（`C:\Users\31669\.gemini\config\plugins\github\skills\github\scripts\gh.cmd api`）直传 Git Data，免去 Windows `schannel` 吊销报错与凭据弹窗；本仓库作者身份：`yigemimangdehaimi <139201864+yigemimangdehaimi@users.noreply.github.com>`（严禁在命令行打印 `GH_TOKEN` 或 `gh auth token`）。

## 4. 当前状态与下一步（M1–M5.8 已全通，仅剩 M6 发行安装器）

- **已完成并验证通过（`点灯大师.exe --self-test` 退出码 `0`，13/13 `all_ok: true`，16 个 MCP 工具，全仓 79 个源码文件均 ≤ 500 行，零外部 CDN；GitHub `v1.5.5` Release 已发布）**：
  - **M1**：离线 VS Code 工作台、Keil `.uvprojx` + `GBK` + `tree-sitter-c` 符号解析、`SIM-STM32-FOC` + `SciPy` 抓数分析出图、`/mcp`、`libngspice-0.dll` 瞬态仿真 + 嘉立创 `7628` 阻抗 + `.ioc` 网表审查、PyInstaller 独立 EXE 打包。
  - **M2**：多轮 OpenAI `tool_calls` SSE 流式闭环、5 角色独立模型、`win32cred` + `DPAPI` 双层加密凭据库、`HardwareBlackboard`、`@` 引用、`MCP resources/prompts`、实验护栏与 `.bak` 快照回滚。
  - **M2.5**：对标 `microsoft/vscode` 的可拖拽 `Sash` 分屏与折叠持久化、`QuickInput`（`Ctrl+P` / `@` / `>` 命令面板）、集成 PowerShell 终端、打开任意本地工程目录、多文件 `Working Set` 审批、Monaco GCC 波浪线；修复 `SKIP_DIRS` 误匹配绝对路径 `dist/` 的隐藏问题。
  - **M3**：`app/req_bom_advisor.py` 与双栏「需求拆解与元器件选型工作台」模态框（真实立创 `Cxxxxx` 编号、SMT 基础库优先、防冲突引脚预算、一键导出 `Hardware/BOM_JLCPCB_SMT.csv` + `hardware_spec.json` + `User/board_pinmux.h` Diff 补丁及共享黑板同步）。
  - **M4**：VS Code `Run & Debug` 侧边栏（`pyelftools` `.elf` 符号与 Flash/RAM 内存条、`flash_lock()` 分步烧录进度条、`pyOCD`/虚拟目标无停机 `Live Watch` 采样与在线改参、`CMSIS-SVD` 中文位域解码器，新增 `mcu_live_watch` / `mcu_inspect_svd`）。
  - **M5**：外部 EDA 实时双向桥 — `eda_plugins/jlceda_bridge/`（自动打包 `.eext` + `/ws/eda/jlceda` WebSocket JSON-RPC 网关）+ `eda_plugins/altium_bridge/`（`X2.exe -RScriptingSystem:RunScript` 进程桥与定制 `.pas` 生成）+ `libngspice-0.dll` 批量阻容 Sweep 暗黑对比图（新增 `sim_run_spice_sweep` / `eda_external_bridge`，总计 **15 个 MCP 工具**）。
  - **M5.5（统一 VS Code 设置中心与工作台 UI 优化）**：对标 `microsoft/vscode` `settingsEditor2.ts`，新增 `app/settings_manager.py`（`settings.json` 持久化、零明文密钥剥离护栏、自定义 `user_skills` `SKILL.md` 增删、中转站 `/models` 探针与模型发现、单遍 `os.walk` 工具链加速扫描）与 `ui/src/components/SettingsEditorPane.tsx`（左侧 `tocTree` 分类、实时搜索与 `@modified`、离线 Monaco JSON 切换、中转站预设与 5 角色独立模型/提示词矩阵）；活动栏底部管理齿轮、`Ctrl+,`、Monaco 面包屑符号导航、实时选项同步、右侧驾驶舱精简联动及状态栏快捷跳转。
  - **M5.6（全量模块化架构拆解与 Pydantic v2 强类型契约加固）**：将原 1,131 行 `SettingsEditorPane.tsx`、1,066 行 `orchestrator.py`、917 行 `App.tsx`、858 行 `mcu_devops.py`、616 行 `main.py`、575 行 `code_ide.py`、535 行 `req_bom_advisor.py`、527 行 `LeftSidebar.tsx`、517 行 `RightAgentCockpit.tsx` 与 504 行 `server.py` 全部拆解为职责单一的领域子包（`app/routers/`、`app/squad/`、`app/ide/`、`app/arch/`、`app/mcu/`、`app/selftest/`、`app/core_container.py`、`app/contracts.py`、`ui/src/api/`、`ui/src/hooks/`、`ui/src/components/{settings,sidebar,cockpit,workbench}/`），保留原有顶层模块兼容门面；全仓 `70` 个源码文件单文件最大物理行数降至 **`464` 行**（`ui/src/App.tsx`），并在 `app/selftest/arch_check.py` 中固化为自动化第 **13** 项自检门禁。
  - **M5.7（需求拆解与选型工作台 v2.0）**：升级为 VS Code 中央全宽标签页（`ARCH_TAB_PATH = '__arch_wizard__'`，`Ctrl+Shift+A` / 活动栏 / 顶栏 / 命令面板），抽取 `BottomPanelPane.tsx`；新增 6 场景模板、基于占用集合的无冲突 STM32 引脚规划器与实时碰撞审计（修复 `FOC ADC` 与 `RS485 USART2` 在 `PA2` 上的隐性冲突）、可编译 HAL `GPIOx`/`GPIO_PIN_n` `User/board_pinmux.h`、离线 SVG 拓扑/电源树与 DFM 清单、可编辑 BOM 表与嘉立创扩展库换料费测算（`¥20/种`）及多轮对话增量调优（`POST /api/v1/arch/refine`、`POST /api/v1/arch/validate`）。
  - **M5.8（直连立创商城 / 嘉立创 SMT 实时搜索与多维筛选）**：新增 `app/arch/lcsc_live_client.py` 对接 **`pro.lceda.cn/api/eda/product/search`**（国内仓 RMB 阶梯价、实时库存、中文关键词、Datasheet PDF、JLCEDA UUID）与 **`jlcpcb.com/.../selectSmtComponentList/v2`**（服务端基础库/扩展库/优选/库存门槛筛选）及磁盘缓存回退，升级 `jlceda_bridge` 插件新增 `search_device` RPC；新增第 **16** 个 MCP 工具 **`lcsc_search_components`**、REST 端点 `POST /api/v1/arch/lcsc/search` 与 `POST /api/v1/arch/bom/refresh_live`；前端新增 `ArchLcscLiveSearchPane.tsx` 与 BOM 实时库存/阶梯价同步、低库存预警及行级 `[搜替代]` 直达跳转。全仓 `79` 个源码文件最大 `480` 行（`app/arch/lcsc_live_client.py`），冻结态 **13/13** 通过（`lcsc_live_online: true`, `source_used: "lceda_cn"`）。
- **下一步优先级（详见 `docs/04-点灯大师_软硬协同与需求选型架构升级计划_v3.0.md` 与 `docs/03-工程交接与后续开发指南_Handoff.md`）**：
  1. **M6（依赖管家下载中心与双形态发布）**：流式下载 + SHA-256 校验解压（`arm-gnu-toolchain`、`openocd`、`clangd`、`stm32-svd-pack`）与绿色版 `.zip` / Inno Setup 安装器 / GitHub Release。
