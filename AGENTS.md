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
├── app/                     # Python 后端微内核与桌面启动器 (main.py / server.py / code_ide.py / serial_hub.py / mcu_devops.py / sim_eda.py / orchestrator.py / secret_store.py / env_manager.py / paths.py)
│   └── ai_bridge/           # AI 开放取数与量化分析层 (analyzer.py / tools_registry.py / mcp_protocol.py)
├── ui/                      # Vite + React + 100% 离线 Monaco + uPlot 前端源码（构建产物在 ui/dist/）
├── toolchains/ngspice/      # 随工程内嵌的便携式 ngspice-47（18 个 DLL + 7 个 XSPICE .cm + spinit）
├── skills/                  # 默认随包内置嵌入式 SKILL.md 技能包（4 个）
├── demo_project/            # STM32F407_FOC_Demo（含真实 GBK 编码 User/main.c、.uvprojx、.ioc、缺陷网表）
├── assets/                  # logo.png 与多尺寸 blinkmaster.ico
├── packaging/               # BlinkMaster.spec / version_info.txt / generate_icon.py / build_release.ps1
├── scripts/                 # env_doctor.py / bootstrap_toolchains.py / setup_dev_env.ps1
├── docs/                    # 设计蓝图、早期初稿、交接指南、toolchain_manifest.json
├── dist/BlinkMaster/        # 已打包独立运行目录（含 点灯大师.exe，21.90 MB；总计 227.57 MB）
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

## 4. 当前状态与下一步（M1 + M2 已通，待推进 M2.5–M5）

- **已完成并验证通过（`点灯大师.exe --self-test` 退出码 `0`，7/7 `all_ok: true`，零外部 CDN）**：
  - **M1**：离线 VS Code 工作台、Keil `.uvprojx` + `GBK` + `tree-sitter-c` 符号解析、`SIM-STM32-FOC` + `SciPy` 抓数分析出图、`/mcp`（9 工具）、`libngspice-0.dll` 瞬态仿真 + 嘉立创 `7628` 阻抗 + `.ioc` 网表审查、PyInstaller 独立 EXE 打包。
  - **M2**：多轮 OpenAI `tool_calls` SSE 流式闭环（含 `reasoning_content` 思考折叠、`ToolTraceCard`、`HardwareBlackboard`、5 角色独立模型路由、`@文件/@capture/@logs/@blackboard` 上下文引用与 `Vision` 多模态自动降级）、Windows 双层原生加密凭据库（`win32cred` + `DPAPI` 回退，磁盘零明文）、`MCP resources/prompts` 扩展与 HTTP/Stdio 双配置导出、AI 实验激励护栏开关与急停解除、`.bak` 快照一键回滚。
- **下一步优先级（详见 `docs/04-点灯大师_软硬协同与需求选型架构升级计划_v3.0.md` 与 `docs/03-工程交接与后续开发指南_Handoff.md`）**：
  1. **M2.5（VS Code 源码级交互体验）**：可拖拽 `Sash` 分割条 + `QuickInput`（`Ctrl+P`/`@`/`>`）+ 集成终端 + 打开任意本地工程 + 多文件 `Working Set` 审批 + Monaco GCC 波浪线。
  2. **M3（需求拆解与元器件选型对话框）**：双栏工作台、防冲突引脚预算、真实立创 `Cxxxxx` 基础库选型、一键导出 `BOM_JLCPCB_SMT.csv` / `hardware_spec.json` / `board_pinmux.h`。
  3. **M4（软件侧编译/烧录/调试闭环）**：`pyOCD` 无停机 `Live Watch`、`OpenOCD`/`STM32_Programmer_CLI` 进度条、`CMSIS-SVD` 寄存器树与实板 SWD `HardFault` 回溯。
  4. **M5（硬件侧外部 EDA 实时桥）**：`eda_plugins/jlceda_bridge`（`.eext` WebSocket/CLI）+ `eda_plugins/altium_bridge`（`X2.exe RunScript`）+ `libngspice-0.dll` 批量扫参对比图。
  5. **M6（依赖管家与安装器）**：流式下载 + SHA-256 校验解压与绿色版 `.zip` / Inno Setup 安装器 / GitHub Release。
