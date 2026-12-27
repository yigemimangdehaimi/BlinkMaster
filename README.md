# 点灯大师（BlinkMaster）

> 面向嵌入式软硬件工程师的独立 Windows 桌面 AI IDE —— **VS Code 五区工作台 + Keil `.uvprojx`/`GBK` 双模代码编辑 + 全串口 `VOFA+` 示波器 + AI 自动抓数与 `SciPy` 量化分析接口（`MCP` / `OpenAPI`）+ `libngspice-0.dll` 与嘉立创叠层阻抗/网表审查**。
>
> **开源仓库**：[github.com/yigemimangdehaimi/BlinkMaster](https://github.com/yigemimangdehaimi/BlinkMaster) ｜ **许可协议**：[MIT License](./LICENSE) ｜ **当前状态**：`v1.5.8 · M1–M5.8 Verified (13/13 Self-Tests, Live LCSC/JLCPCB Search API, 16 MCP Tools, <=500 Lines/File Gate)`

## 1. 迁移到新文件夹怎么打开？

整个 **`BlinkMaster\`** 文件夹已整理为 **100% 自包含工程**（已内嵌 `ngspice-47` 便携 DLL/`.cm`、全部设计文档、构建脚本、示例工程与打包好的 `点灯大师.exe`）：

1. 直接将本 **`BlinkMaster\`** 文件夹完整复制/移动到你希望的新位置。
2. 在 Antigravity / VS Code / IDE 中打开该新文件夹，根目录下的 **`AGENTS.md`** 会自动向 AI 提供完整工程上下文与踩坑规则。

## 2. 立即运行已打包程序

- 本机构建后可双击根目录 **`启动点灯大师.cmd`**（或直接运行 `dist\BlinkMaster\点灯大师.exe`）。
- 若你从 GitHub 全新克隆源码（仓库默认不追踪大体积构建产物 `dist/` 与 `ui/dist/`），请先按下方第 3 节「方式 B」运行 `scripts\setup_dev_env.ps1` 与 `packaging\build_release.ps1` 本地构建（或前往 GitHub Releases 下载绿色发行包）。
- 首次打开无需配置 API Key，即可直接体验：
  1. 左侧 **Keil 分组 / 物理树** 切换查看 `GBK` 编码 `User/main.c`，点击 **C/C++ 符号大纲** 跳转；
  2. 底部 **`VOFA+` 实时示波器** 观察虚拟 `SIM-STM32-FOC` 200Hz 波形，点 **AI 激励抓数 + SciPy 分析** 弹窗查看诊断图；
  3. 右侧 **AI 战队驾驶舱** 一键体验 `PID 自动整定`（弹窗进入 **Monaco DiffEditor** 审批红绿补丁）、`HardFault 源码定位`、`.ioc 与网表冲突审查`；
  4. 左侧 **MCP 接口中心** 一键复制 JSON 配置，供 Cursor / Antigravity / Claude Desktop 外部 AI 自动抓数分析；
  5. 点击活动栏左下角 **⚙ 管理图标** 或按 **`Ctrl+,`** 打开统一 **VS Code 风格设置中心**（集中配置编辑器、工作台、AI 中转站/加密凭据/五角色模型与提示词、自定义 `SKILL.md` 技能、串口/UDP 转发及外部工具链路径，支持 `{ } 打开设置 (JSON)`）；
  6. 点击活动栏 **📋 需求选型图标** 或按 **`Ctrl+Shift+A`** 打开全宽 **需求拆解与立创实时选型工作台 v2.0**（直连立创商城 `pro.lceda.cn` 与嘉立创 SMT `selectSmtComponentList/v2` 实时搜索与多维筛选、RMB 阶梯价/现货库存同步与低库存预警、无冲突 STM32 引脚规划、可编译 HAL `board_pinmux.h` 与离线 SVG 系统拓扑图）。

## 3. 继续开发与重新打包

### 方式 A：复用本机已装好的 `.venv`（推荐，零下载）
- 启动开发态：双击 **`启动开发模式.cmd`**（自动检测本地 `.venv` → 同级 `embedded-agent-runtime\.venv` → 本机原 `.venv`）。
- 重新构建并打包 EXE：
  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File packaging\build_release.ps1
  ```

### 方式 B：在全新电脑或纯独立环境建 `.venv`
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup_dev_env.ps1
```
完成后会生成工程内 `.venv\` 与 `ui\node_modules\` 并自动执行 `scripts\env_doctor.py` 更新 `docs\toolchain_manifest.json`。

## 4. 外部 AI 客户端接入（MCP & OpenAPI）

点灯大师启动后会在纯英文数据目录写入 `runtime_endpoint.json`（含当前回环地址 `base_url`）：
- **HTTP MCP 端点**：`POST http://127.0.0.1:<port>/mcp`（JSON-RPC 2.0，暴露 **16** 个嵌入式抓数/分析/编辑/仿真/立创实时搜料工具）
- **stdio MCP 代理**：`dist\BlinkMaster\点灯大师.exe --mcp-stdio`
- **OpenAPI 交互文档**：`http://127.0.0.1:<port>/docs`

## 5. 文档索引

- [AGENTS.md](./AGENTS.md) — 工程上下文、开发规则与 Windows 实测避坑指南
- [docs/04-点灯大师_软硬协同与需求选型架构升级计划_v3.0.md](./docs/04-点灯大师_软硬协同与需求选型架构升级计划_v3.0.md) — **最新 v3.0 规划**（需求拆解与立创选型工作台、对标 `microsoft/vscode` 软件体验与外部嘉立创/AD 双向桥）
- [docs/01-点灯大师_工程设计与开发计划_v2.1.md](./docs/01-点灯大师_工程设计与开发计划_v2.1.md) — 完整架构设计蓝图（v2.1）
- [docs/02-早期需求拆解与架构选型初稿.md](./docs/02-早期需求拆解与架构选型初稿.md) — 早期需求与选型讨论存档
- [docs/03-工程交接与后续开发指南_Handoff.md](./docs/03-工程交接与后续开发指南_Handoff.md) — 模块清单、API/MCP 矩阵与 M2–M5 迭代路线
- [docs/toolchain_manifest.json](./docs/toolchain_manifest.json) — 最新 6 大类全量依赖实测体检报告
