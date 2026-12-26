import React, { useEffect, useMemo, useRef, useState } from 'react'
import { Files, Search, Cpu, Zap, PlugZap, Wrench, X, Terminal, Activity, AlertCircle,
  Lightbulb, OctagonX, FolderOpen, FileDiff, TerminalSquare, Check, ClipboardList, Settings,
} from 'lucide-react'
import { ActivityView, LeftSidebar } from './components/LeftSidebar'
import { MonacoEditorPane } from './components/MonacoEditorPane'
import { OscilloscopePane } from './components/OscilloscopePane'
import { RightAgentCockpit } from './components/RightAgentCockpit'
import { QuickCommandItem, QuickFileItem, QuickInputModal } from './components/QuickInputModal'
import { TerminalPane } from './components/TerminalPane'
import { RequirementWizardModal } from './components/RequirementWizardModal'
import { SettingsEditorPane } from './components/SettingsEditorPane'
import {
  AppSettings, CaptureResult, OpenTab, SerialLog, SerialSample,
  SettingsSectionId, SkillDetailItem, StagedPatch, WorkspaceData,
} from './types'

const SETTINGS_TAB_PATH = '__settings__'

const LAYOUT_KEY = 'blinkmaster_layout_v1'

interface LayoutPrefs {
  leftW: number
  rightW: number
  bottomH: number
  showLeft: boolean
  showRight: boolean
  showBottom: boolean
}

const DEFAULT_LAYOUT: LayoutPrefs = {
  leftW: 256,
  rightW: 320,
  bottomH: 236,
  showLeft: true,
  showRight: true,
  showBottom: true,
}

function loadLayout(): LayoutPrefs {
  try {
    const raw = localStorage.getItem(LAYOUT_KEY)
    if (raw) {
      const parsed = JSON.parse(raw)
      return { ...DEFAULT_LAYOUT, ...parsed }
    }
  } catch {}
  return DEFAULT_LAYOUT
}

export default function App() {
  const [activity, setActivity] = useState<ActivityView>('explorer')
  const [workspace, setWorkspace] = useState<WorkspaceData | null>(null)
  const [allFiles, setAllFiles] = useState<QuickFileItem[]>([])
  const [tabs, setTabs] = useState<OpenTab[]>([])
  const [activePath, setActivePath] = useState<string | null>(null)
  const [activePatch, setActivePatch] = useState<StagedPatch | null>(null)
  const [jumpLine, setJumpLine] = useState<{ line: number; nonce: number } | null>(null)
  const [cursor, setCursor] = useState({ line: 1, col: 1 })
  const [bottomTab, setBottomTab] = useState<'scope' | 'terminal' | 'serial' | 'problems'>('scope')
  const [envInfo, setEnvInfo] = useState<any>(null)
  const [aiToolsData, setAiToolsData] = useState<any>(null)
  const [squadCfg, setSquadCfg] = useState<any>(null)
  const [appSettings, setAppSettings] = useState<AppSettings | null>(null)
  const [defaultSettings, setDefaultSettings] = useState<AppSettings | null>(null)
  const [skillsList, setSkillsList] = useState<SkillDetailItem[]>([])
  const [settingsFile, setSettingsFile] = useState<string>('')
  const [settingsSection, setSettingsSection] = useState<SettingsSectionId>('ai_models')
  const [settingsJsonMode, setSettingsJsonMode] = useState(false)
  const [samples, setSamples] = useState<SerialSample[]>([])
  const [logs, setLogs] = useState<SerialLog[]>([])
  const [serialStatus, setSerialStatus] = useState<any>(null)
  const [lastCapture, setLastCapture] = useState<CaptureResult | null>(null)
  const [capturing, setCapturing] = useState(false)
  const [toast, setToast] = useState<string | null>(null)
  const [layout, setLayout] = useState<LayoutPrefs>(loadLayout)
  const [quickOpen, setQuickOpen] = useState(false)
  const [quickPrefix, setQuickPrefix] = useState<'' | '@' | '>'>('')
  const [wizardOpen, setWizardOpen] = useState(false)
  const [folderModal, setFolderModal] = useState<{ open: boolean; recent: string[]; input: string }>({
    open: false,
    recent: [],
    input: '',
  })
  const samplesBuf = useRef<SerialSample[]>([])
  const scopeLimitRef = useRef<number>(360)

  const notify = (msg: string) => {
    setToast(msg)
    setTimeout(() => setToast((t) => (t === msg ? null : t)), 3000)
  }

  useEffect(() => {
    try {
      localStorage.setItem(LAYOUT_KEY, JSON.stringify(layout))
    } catch {}
  }, [layout])

  const refreshFiles = async () => {
    const r = await fetch('/api/v1/ide/files').then((x) => x.json()).catch(() => null)
    if (r?.ok && Array.isArray(r.files)) setAllFiles(r.files)
  }

  const refreshWorkspace = async () => {
    const ws = await fetch('/api/v1/ide/workspace').then((r) => r.json())
    setWorkspace(ws)
    await refreshFiles()
    return ws
  }

  const applySettingsResponse = (res: any) => {
    if (!res?.ok) return
    if (res.settings) {
      setAppSettings(res.settings)
      scopeLimitRef.current = Number(res.settings.serial?.scopeWindowPoints || 360)
    }
    if (res.defaults) setDefaultSettings(res.defaults)
    if (res.squad) setSquadCfg(res.squad)
    if (Array.isArray(res.skills)) setSkillsList(res.skills)
    if (res.settings_file) setSettingsFile(res.settings_file)
  }

  const saveUnifiedSettings = async (
    patch: any,
    opts?: { replaceAll?: boolean; resetKey?: string; squad?: any },
  ) => {
    const res = await fetch('/api/v1/settings', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        ...(Object.keys(patch || {}).length ? { settings: patch } : {}),
        ...(opts?.replaceAll ? { replace_all: true } : {}),
        ...(opts?.resetKey ? { reset_key: opts.resetKey } : {}),
        ...(opts?.squad ? { squad: opts.squad } : {}),
      }),
    }).then((r) => r.json())
    applySettingsResponse(res)
    if (res?.settings?.serial) {
      fetch('/api/v1/serial/ports').then((r) => r.json()).then((p) => {
        if (p?.status) setSerialStatus(p.status)
      }).catch(() => {})
    }
    return res
  }

  const openSettings = (section: SettingsSectionId = 'ai_models', jsonMode = false) => {
    setActivePatch(null)
    setSettingsSection(section)
    setSettingsJsonMode(jsonMode)
    setTabs((prev) =>
      prev.some((t) => t.path === SETTINGS_TAB_PATH)
        ? prev
        : [
            ...prev,
            {
              path: SETTINGS_TAB_PATH,
              name: '⚙ 设置',
              encoding: 'json',
              language: 'json',
              content: '',
              dirty: false,
              symbols: [],
            },
          ],
    )
    setActivePath(SETTINGS_TAB_PATH)
  }

  const refreshEnv = async () => {
    const env = await fetch('/api/v1/env?force=true').then((r) => r.json())
    setEnvInfo(env)
  }

  const refreshAll = async () => {
    const [ws, env, tools, cfg, unified] = await Promise.all([
      fetch('/api/v1/ide/workspace').then((r) => r.json()),
      fetch('/api/v1/env').then((r) => r.json()),
      fetch('/api/v1/ai/tools').then((r) => r.json()),
      fetch('/api/v1/squad/config').then((r) => r.json()),
      fetch('/api/v1/settings').then((r) => r.json()).catch(() => null),
    ])
    setWorkspace(ws)
    setEnvInfo(env)
    setAiToolsData(tools)
    setSquadCfg(cfg)
    if (unified?.ok) {
      applySettingsResponse(unified)
      if (unified.settings?.workbench?.defaultBottomTab) {
        setBottomTab(unified.settings.workbench.defaultBottomTab)
      }
    }
    refreshFiles()
    // Open demo GBK main.c automatically on startup if present
    openFile('User/main.c')
  }

  useEffect(() => {
    refreshAll().catch(() => {})

    const wsProto = location.protocol === 'https:' ? 'wss' : 'ws'
    const sock = new WebSocket(`${wsProto}://${location.host}/ws/stream`)
    sock.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data)
        if (msg.status) setSerialStatus(msg.status)
        const incoming: SerialSample[] = msg.data || msg.samples || []
        if (incoming.length) {
          samplesBuf.current = [...samplesBuf.current, ...incoming].slice(-scopeLimitRef.current)
          setSamples(samplesBuf.current)
        }
        if (msg.logs && msg.logs.length) {
          setLogs((prev) => [...prev, ...msg.logs].slice(-200))
        }
      } catch {}
    }
    return () => sock.close()
  }, [])

  // VS Code global keyboard shortcuts
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const mod = e.ctrlKey || e.metaKey
      if (mod && e.shiftKey && e.key.toLowerCase() === 'p') {
        e.preventDefault()
        setQuickPrefix('>')
        setQuickOpen(true)
      } else if (e.key === 'F1') {
        e.preventDefault()
        setQuickPrefix('>')
        setQuickOpen(true)
      } else if (mod && e.shiftKey && e.key.toLowerCase() === 'o') {
        e.preventDefault()
        setQuickPrefix('@')
        setQuickOpen(true)
      } else if (mod && !e.shiftKey && e.key.toLowerCase() === 'p') {
        e.preventDefault()
        setQuickPrefix('')
        setQuickOpen(true)
      } else if (mod && !e.altKey && e.key.toLowerCase() === 'b') {
        e.preventDefault()
        setLayout((l) => ({ ...l, showLeft: !l.showLeft }))
      } else if (mod && e.altKey && e.key.toLowerCase() === 'b') {
        e.preventDefault()
        setLayout((l) => ({ ...l, showRight: !l.showRight }))
      } else if (mod && e.key.toLowerCase() === 'j') {
        e.preventDefault()
        setLayout((l) => ({ ...l, showBottom: !l.showBottom }))
      } else if (mod && e.key === ',') {
        e.preventDefault()
        openSettings('ai_models', false)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  // Pointer-capture resizable Sash drag helper (VS Code sash parity)
  const startSashDrag = (kind: 'left' | 'right' | 'bottom', e: React.PointerEvent<HTMLDivElement>) => {
    e.preventDefault()
    const target = e.currentTarget
    target.setPointerCapture(e.pointerId)
    const startX = e.clientX
    const startY = e.clientY
    const startLayout = { ...layout }

    const onMove = (ev: PointerEvent) => {
      if (kind === 'left') {
        const w = Math.max(180, Math.min(480, startLayout.leftW + (ev.clientX - startX)))
        setLayout((l) => ({ ...l, leftW: w, showLeft: true }))
      } else if (kind === 'right') {
        const w = Math.max(250, Math.min(540, startLayout.rightW - (ev.clientX - startX)))
        setLayout((l) => ({ ...l, rightW: w, showRight: true }))
      } else {
        const h = Math.max(140, Math.min(480, startLayout.bottomH - (ev.clientY - startY)))
        setLayout((l) => ({ ...l, bottomH: h, showBottom: true }))
      }
    }
    const onUp = () => {
      window.removeEventListener('pointermove', onMove)
      window.removeEventListener('pointerup', onUp)
    }
    window.addEventListener('pointermove', onMove)
    window.addEventListener('pointerup', onUp)
  }

  const openFile = async (path: string, line?: number) => {
    setActivePatch(null)
    const exist = tabs.find((t) => t.path === path)
    if (exist) {
      setActivePath(path)
      if (line) setJumpLine({ line, nonce: Date.now() })
      return
    }
    const r = await fetch(`/api/v1/ide/file?path=${encodeURIComponent(path)}`)
    if (!r.ok) return
    const f = await r.json()
    const newTab: OpenTab = {
      path: f.path,
      name: f.name,
      encoding: f.encoding,
      language: f.language,
      content: f.content,
      dirty: false,
      symbols: f.symbols || [],
    }
    setTabs((prev) => (prev.some((t) => t.path === f.path) ? prev : [...prev, newTab]))
    setActivePath(f.path)
    if (line) setJumpLine({ line, nonce: Date.now() })
  }

  const closeTab = (path: string, e: React.MouseEvent) => {
    e.stopPropagation()
    setTabs((prev) => {
      const next = prev.filter((t) => t.path !== path)
      if (activePath === path) setActivePath(next.length ? next[next.length - 1].path : null)
      return next
    })
  }

  const activeTab = tabs.find((t) => t.path === activePath) || null
  const isSettingsTabActive = !activePatch && activePath === SETTINGS_TAB_PATH

  const saveActive = async () => {
    if (!activeTab) return
    const r = await fetch('/api/v1/ide/file', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path: activeTab.path, content: activeTab.content, encoding: activeTab.encoding }),
    }).then((x) => x.json())
    if (r.ok) {
      setTabs((prev) => prev.map((t) => (t.path === activeTab.path ? { ...t, dirty: false, symbols: r.symbols || t.symbols } : t)))
      notify(`已按 ${r.encoding.toUpperCase()} 无损保存 ${activeTab.name}`)
    }
  }

  const handleOpenProject = async () => {
    const res = await fetch('/api/v1/ide/open_folder', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ native_dialog: true }),
    }).then((r) => r.json())
    if (res.ok && res.workspace) {
      setWorkspace(res.workspace)
      setTabs([])
      setActivePath(null)
      setActivePatch(null)
      refreshFiles()
      notify(`已打开工程：${res.workspace.name}`)
    } else if (res.needs_path_modal) {
      setFolderModal({ open: true, recent: res.recent || [], input: res.current || '' })
    }
  }

  const openFolderByPath = async (folderPath: string) => {
    const clean = folderPath.trim()
    if (!clean) return
    const res = await fetch('/api/v1/ide/open_folder', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path: clean }),
    }).then((r) => r.json())
    if (res.ok && res.workspace) {
      setFolderModal((m) => ({ ...m, open: false }))
      setWorkspace(res.workspace)
      setTabs([])
      setActivePath(null)
      setActivePatch(null)
      refreshFiles()
      notify(`已切换工程：${res.workspace.name}`)
    } else {
      notify(res.detail || '打开目录失败')
    }
  }

  const handleBuild = async () => {
    const res = await fetch('/api/v1/mcu/build', { method: 'POST' }).then((r) => r.json())
    setWorkspace((w) => (w ? { ...w, diagnostics: res.diagnostics || [] } : w))
    if (res.diagnostics?.length) setBottomTab('problems')
    notify(res.ok ? '编译检查通过 ✓' : `编译检查发现 ${res.diagnostics?.length || 0} 项诊断`)
    return res
  }

  const handleCaptureAnalyze = async (stimulusCmd?: string) => {
    setCapturing(true)
    try {
      const res = await fetch('/api/v1/telemetry/capture', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ duration_ms: 1200, stimulus_cmd: stimulusCmd || 'step 1400', pre_trigger_ms: 120 }),
      }).then((r) => r.json())
      setLastCapture(res)
      if (res.ok) notify(`抓数完成：${res.samples} 点，超调 ${res.step_response?.overshoot_pct ?? 0}%`)
    } finally {
      setCapturing(false)
    }
  }

  const sendSerial = async (cmd: string) => {
    await fetch('/api/v1/serial/send', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ cmd, source: 'user' }),
    })
  }

  const triggerEstop = async () => {
    const st = await fetch('/api/v1/serial/estop', { method: 'POST' }).then((r) => r.json())
    setSerialStatus(st)
    notify('已触发全局急停（目标归零，阻断 AI 写入）')
  }

  const handleResetEstop = async () => {
    const st = await fetch('/api/v1/serial/reset_estop', { method: 'POST' }).then((r) => r.json())
    setSerialStatus(st)
    notify('已解除全局急停锁定')
  }

  const handleToggleGuardrail = async (allowed: boolean) => {
    const st = await fetch('/api/v1/serial/guardrail', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ auto_experiment_allowed: allowed }),
    }).then((r) => r.json())
    setSerialStatus(st)
    notify(allowed ? '已开启 AI 自动实验激励权限' : '已锁定 AI 自动实验激励（仅只读抓数）')
  }

  const handleRollbackSnapshot = async () => {
    if (!activeTab) return
    const listRes = await fetch(`/api/v1/ide/snapshots?rel_path=${encodeURIComponent(activeTab.path)}`).then((r) => r.json())
    const latest = listRes?.snapshots?.[0]
    if (!latest) {
      notify(`${activeTab.name} 暂无可用备份快照`)
      return
    }
    const restored = await fetch('/api/v1/ide/snapshots/restore', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ snapshot_id: latest.snapshot_id, rel_path: activeTab.path }),
    }).then((r) => r.json())
    if (restored.ok) {
      setTabs((prev) =>
        prev.map((t) => (t.path === activeTab.path ? { ...t, content: restored.content, encoding: restored.encoding, dirty: false, symbols: restored.symbols || t.symbols } : t)),
      )
      notify(`已从快照回滚 ${activeTab.name} (${restored.encoding.toUpperCase()})`)
    }
  }

  const handleAcceptPatch = async (patchId: string) => {
    const res = await fetch(`/api/v1/ide/patches/${patchId}/accept`, { method: 'POST' }).then((r) => r.json())
    if (res.ok && res.saved) {
      const savedPath = res.saved.path
      await refreshWorkspace()
      if (activePatch && activePatch.patch_id === patchId) {
        const proposed = activePatch.proposed_content
        setTabs((prev) =>
          prev.some((t) => t.path === savedPath)
            ? prev.map((t) => (t.path === savedPath ? { ...t, content: proposed, dirty: false, symbols: res.saved.symbols || t.symbols } : t))
            : prev,
        )
        setActivePatch(null)
        await openFile(savedPath)
      }
      notify(`已接受补丁并写入 ${savedPath}`)
    }
  }

  const handleRejectPatch = async (patchId: string) => {
    await fetch(`/api/v1/ide/patches/${patchId}/reject`, { method: 'POST' })
    if (activePatch?.patch_id === patchId) setActivePatch(null)
    await refreshWorkspace()
    notify('已拒绝该 AI 补丁')
  }

  const handleAcceptAll = async () => {
    if (appSettings?.workbench?.confirmAcceptAllPatches) {
      if (!window.confirm(`确认一次性接受全部 ${pendingPatches.length} 个 AI 补丁并写入磁盘吗？`)) return
    }
    const res = await fetch('/api/v1/ide/patches/accept_all', { method: 'POST' }).then((r) => r.json())
    setActivePatch(null)
    await refreshWorkspace()
    notify(`已批量接受 ${res.count || 0} 个 AI 补丁`)
  }

  const handleRejectAll = async () => {
    const res = await fetch('/api/v1/ide/patches/reject_all', { method: 'POST' }).then((r) => r.json())
    setActivePatch(null)
    await refreshWorkspace()
    notify(`已批量拒绝 ${res.count || 0} 个 AI 补丁`)
  }

  const handleDecodeFault = async () => {
    const res = await fetch('/api/v1/mcu/decode_fault', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }).then((r) => r.json())
    if (res.source_location) {
      setWorkspace((w) => (w ? { ...w, hardfault_marker: { file: res.source_location.file, line: res.source_location.line, message: res.summary } } : w))
      await openFile(res.source_location.file, res.source_location.line)
    }
    return res
  }

  const refreshToolsMeta = async () => {
    const tools = await fetch('/api/v1/ai/tools').then((r) => r.json()).catch(() => null)
    if (tools) setAiToolsData(tools)
  }

  const handleArtifact = (artifact: { kind: string; data: any }) => {
    if (artifact.kind === 'capture' && artifact.data?.ok) {
      setLastCapture(artifact.data)
    } else if (artifact.kind === 'jump_to' && artifact.data?.file) {
      setWorkspace((w) => (w ? { ...w, hardfault_marker: { file: artifact.data.file, line: artifact.data.line, message: 'HardFault' } } : w))
      openFile(artifact.data.file, artifact.data.line)
    } else if (artifact.kind === 'patch') {
      refreshWorkspace()
    }
    refreshToolsMeta()
  }

  const pendingPatches = useMemo(
    () => (workspace?.patches || []).filter((p) => p.status === 'pending'),
    [workspace?.patches],
  )

  const commands: QuickCommandItem[] = useMemo(
    () => [
      { id: 'open_settings_ui', label: '首选项: 打开设置 (UI)', detail: '统一配置 IDE 与所有 AI / 多模型 / 技能参数', shortcut: 'Ctrl+,', action: () => openSettings('ai_models', false) },
      { id: 'open_settings_json', label: '首选项: 打开设置 (JSON)', detail: '使用离线 Monaco 编辑 settings.json', action: () => openSettings('editor', true) },
      { id: 'open_settings_ai', label: 'AI: 打开多模型中转站与五角色设置', detail: '测试连接、拉取模型列表与配置加密 API Key', action: () => openSettings('ai_models', false) },
      { id: 'req_wizard', label: '立项: 打开需求拆解与元器件选型工作台', detail: '真实立创 C 编号 BOM + 引脚预算 + board_pinmux.h', action: () => setWizardOpen(true) },
      { id: 'open_folder', label: '打开本地工程文件夹…', detail: '切换 Keil / CubeIDE / CMake 工程', action: handleOpenProject },
      { id: 'build', label: 'MCU: 运行编译语法检查', detail: '解析 GCC 错误并渲染波浪线', action: () => { handleBuild() } },
      { id: 'fault', label: 'MCU: 解码最新 HardFault 并定位源码', action: () => { handleDecodeFault() } },
      { id: 'capture', label: 'VOFA+: AI 激励抓数 + SciPy 分析', action: () => { setBottomTab('scope'); handleCaptureAnalyze() } },
      { id: 'toggle_left', label: '视图: 切换左侧资源管理器', shortcut: 'Ctrl+B', action: () => setLayout((l) => ({ ...l, showLeft: !l.showLeft })) },
      { id: 'toggle_bottom', label: '视图: 切换底部面板', shortcut: 'Ctrl+J', action: () => setLayout((l) => ({ ...l, showBottom: !l.showBottom })) },
      { id: 'toggle_right', label: '视图: 切换右侧 AI 战队驾驶舱', shortcut: 'Ctrl+Alt+B', action: () => setLayout((l) => ({ ...l, showRight: !l.showRight })) },
      { id: 'show_term', label: '面板: 打开集成终端 Terminal', action: () => { setLayout((l) => ({ ...l, showBottom: true })); setBottomTab('terminal') } },
      { id: 'show_mcp', label: 'AI: 打开 MCP 开放接口中心', action: () => { setLayout((l) => ({ ...l, showLeft: true })); setActivity('mcp') } },
      { id: 'show_spice', label: '硬件: 打开 SPICE 与嘉立创叠层面板', action: () => { setLayout((l) => ({ ...l, showLeft: true })); setActivity('eda_spice') } },
      { id: 'reset_layout', label: '视图: 重置工作台默认分屏尺寸', action: () => setLayout(DEFAULT_LAYOUT) },
    ],
    [workspace, activeTab],
  )

  const hardfaultLine =
    workspace?.hardfault_marker && activeTab && workspace.hardfault_marker.file === activeTab.path
      ? workspace.hardfault_marker.line
      : null

  const problemCount = (workspace?.hardfault_marker ? 1 : 0) + (workspace?.diagnostics?.length || 0)

  const actBtn = (id: ActivityView, icon: React.ReactNode, title: string) => (
    <button
      onClick={() => {
        if (activity === id && layout.showLeft) {
          setLayout((l) => ({ ...l, showLeft: false }))
        } else {
          setActivity(id)
          setLayout((l) => ({ ...l, showLeft: true }))
        }
      }}
      title={title}
      className={`w-11 h-11 flex items-center justify-center relative hover:text-white ${
        layout.showLeft && activity === id ? 'text-white border-l-2 border-[#007acc]' : 'text-[#858585]'
      }`}
    >
      {icon}
    </button>
  )

  const uiScale = appSettings?.workbench?.uiFontScale ?? 100

  return (
    <div
      className="h-screen w-screen flex flex-col bg-[#181818] text-[#cccccc] overflow-hidden"
      style={uiScale !== 100 ? { fontSize: `${uiScale}%` } : undefined}
    >
      {/* Title Bar with VS Code Command Center */}
      <div className="h-8 bg-[#1f1f23] border-b border-[#333337] flex items-center justify-between gap-2 px-3 text-xs shrink-0">
        <div className="flex items-center gap-2 font-semibold text-[#e6e6e6] shrink-0">
          <Lightbulb size={14} className="text-[#ffd23f]" />
          <span>点灯大师</span>
          <button
            onClick={handleOpenProject}
            className="flex items-center gap-1 px-2 py-0.5 rounded bg-[#2d2d30] hover:bg-[#3c3c40] text-[#ddd] text-[11px] font-normal"
            title="打开本地 Keil / STM32CubeIDE / CMake 工程"
          >
            <FolderOpen size={12} className="text-[#dcb67a]" /> 打开工程
          </button>
          <button
            onClick={() => setWizardOpen(true)}
            className="flex items-center gap-1 px-2 py-0.5 rounded bg-[#007acc]/30 hover:bg-[#007acc]/55 border border-[#007acc]/50 text-[#9cdcfe] text-[11px] font-normal"
            title="从一句话需求拆解电源树、引脚预算与真实立创商城 BOM"
          >
            <ClipboardList size={12} /> 需求拆解与选型
          </button>
        </div>

        {/* Center Command Center (VS Code QuickInput trigger) */}
        <button
          onClick={() => { setQuickPrefix(''); setQuickOpen(true) }}
          className="flex-1 max-w-md h-5.5 py-0.5 px-3 rounded bg-[#2a2a2e] hover:bg-[#333338] border border-[#3e3e44] text-[11px] text-[#9d9d9d] flex items-center justify-center gap-2 truncate"
          title="Ctrl+P 搜索文件 · Ctrl+Shift+O 跳符号 · Ctrl+Shift+P 命令面板"
        >
          <Search size={11} />
          <span className="truncate">{workspace?.name || 'BlinkMaster'} — 搜索文件 (Ctrl+P) / &gt; 命令面板</span>
        </button>

        <div className="flex items-center gap-2 shrink-0">
          {toast && <span className="px-2 py-0.5 rounded bg-emerald-700/40 text-emerald-200 text-[11px] max-w-xs truncate">{toast}</span>}
          <button
            onClick={() => openSettings('ai_models', false)}
            className="flex items-center gap-1 px-2 py-0.5 rounded bg-[#2d2d30] hover:bg-[#3c3c40] text-[#ddd] text-[11px]"
            title="打开统一设置中心 (Ctrl+,)"
          >
            <Settings size={12} className="text-[#4fc1ff]" /> 设置
          </button>
          {serialStatus?.emergency_stopped && (
            <button onClick={handleResetEstop} className="px-2 py-0.5 rounded bg-amber-600 hover:bg-amber-500 text-white text-[11px] font-medium">
              解除急停
            </button>
          )}
          <button onClick={triggerEstop} className="flex items-center gap-1 px-2 py-0.5 rounded bg-rose-700/85 hover:bg-rose-600 text-white text-[11px] font-medium">
            <OctagonX size={12} /> 急停
          </button>
        </div>
      </div>

      {/* Main 5-Zone Workbench with Resizable Sashes */}
      <div className="flex-1 flex min-h-0 overflow-hidden">
        {/* Zone 1: Activity Bar */}
        <div className="w-11 bg-[#181818] border-r border-[#333337] flex flex-col items-center shrink-0">
          {actBtn('explorer', <Files size={19} />, '工程资源管理器 (Ctrl+B)')}
          {actBtn('search', <Search size={19} />, '全局搜索')}
          {actBtn('mcu', <Cpu size={19} />, 'MCU 构建 / 烧录 / HardFault')}
          {actBtn('eda_spice', <Zap size={19} />, 'libngspice 仿真 & 嘉立创叠层 / EDA 审查')}
          {actBtn('mcp', <PlugZap size={19} />, 'AI 自动抓数接口 & MCP Server')}
          {actBtn('env', <Wrench size={19} />, '首启环境体检与依赖管家')}
          <div className="mt-auto pb-1.5 flex flex-col items-center">
            <button
              onClick={() => openSettings('ai_models', false)}
              title="管理: 统一设置 (IDE & AI) · Ctrl+,"
              className={`w-11 h-11 flex items-center justify-center relative hover:text-white ${
                isSettingsTabActive ? 'text-white border-l-2 border-[#007acc]' : 'text-[#858585]'
              }`}
            >
              <Settings size={19} />
            </button>
          </div>
        </div>

        {/* Zone 2: Primary Left Sidebar */}
        {layout.showLeft && (
          <>
            <div style={{ width: layout.leftW }} className="shrink-0 min-h-0">
              <LeftSidebar
                view={activity}
                workspace={workspace}
                symbols={activeTab?.symbols || []}
                envInfo={envInfo}
                aiToolsData={aiToolsData}
                defaultTreeMode={appSettings?.workbench?.defaultTreeMode || 'keil'}
                onOpenFile={openFile}
                onJumpLine={(line) => setJumpLine({ line, nonce: Date.now() })}
                onBuild={handleBuild}
                onFlash={async () => fetch('/api/v1/mcu/flash', { method: 'POST' }).then((r) => r.json())}
                onDecodeFault={handleDecodeFault}
                onRunSpice={async (circuit, r_ohm, c_uf, l_uh) =>
                  fetch('/api/v1/sim/spice', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ circuit, r_ohm, c_uf, l_uh }) }).then((r) => r.json())
                }
                onCalcStackup={async (stackup_id, width_mm, gap_mm) =>
                  fetch('/api/v1/sim/stackup', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ stackup_id, width_mm, gap_mm }) }).then((r) => r.json())
                }
                onAuditEda={async () => fetch('/api/v1/eda/audit', { method: 'POST' }).then((r) => r.json())}
                onSearch={async (q) => (await fetch(`/api/v1/ide/search?q=${encodeURIComponent(q)}`).then((r) => r.json())).hits || []}
              />
            </div>
            <div
              onPointerDown={(e) => startSashDrag('left', e)}
              onDoubleClick={() => setLayout((l) => ({ ...l, leftW: DEFAULT_LAYOUT.leftW }))}
              className="w-1 cursor-col-resize bg-transparent hover:bg-[#007acc] active:bg-[#007acc] transition-colors shrink-0"
              title="拖拽调整宽度（双击复位）"
            />
          </>
        )}

        {/* Center Column: Zone 3 (Editor) + Zone 4 (Bottom Panel) */}
        <div className="flex-1 flex flex-col min-w-0 min-h-0 overflow-hidden">
          {/* Multi-File Working Set (Pending AI Patches) */}
          {pendingPatches.length > 0 && (
            <div className="px-2 py-1 bg-[#2b2316] border-b border-[#6e5225] flex items-center justify-between gap-2 text-[11px] shrink-0">
              <div className="flex items-center gap-1.5 min-w-0 overflow-x-auto">
                <span className="flex items-center gap-1 text-amber-300 font-semibold shrink-0">
                  <FileDiff size={12} /> 待审变更集 ({pendingPatches.length})
                </span>
                {pendingPatches.map((p) => (
                  <button
                    key={p.patch_id}
                    onClick={() => setActivePatch(p)}
                    className={`px-1.5 py-0.5 rounded shrink-0 ${
                      activePatch?.patch_id === p.patch_id ? 'bg-amber-600 text-white' : 'bg-[#3b301f] text-amber-200 hover:bg-amber-700/60'
                    }`}
                  >
                    {p.rel_path}
                  </button>
                ))}
              </div>
              <div className="flex items-center gap-1 shrink-0">
                <button onClick={handleAcceptAll} className="px-2 py-0.5 rounded bg-emerald-700 hover:bg-emerald-600 text-white flex items-center gap-1">
                  <Check size={10} /> 全部接受
                </button>
                <button onClick={handleRejectAll} className="px-2 py-0.5 rounded bg-rose-800 hover:bg-rose-700 text-white">
                  全部拒绝
                </button>
              </div>
            </div>
          )}

          {/* Tab Bar */}
          <div className="h-8 bg-[#252526] border-b border-[#333337] flex items-center overflow-x-auto shrink-0">
            {tabs.map((t) => (
              <div
                key={t.path}
                onClick={() => { setActivePatch(null); setActivePath(t.path) }}
                className={`h-full px-3 flex items-center gap-2 cursor-pointer border-r border-[#333337] text-xs shrink-0 ${
                  !activePatch && activePath === t.path ? 'bg-[#1e1e1e] text-white border-t-2 border-t-[#007acc]' : 'bg-[#2d2d2d] text-[#969696] hover:bg-[#262626]'
                }`}
              >
                <span>{t.name}{t.dirty ? ' ●' : ''}</span>
                <X size={12} onClick={(e) => closeTab(t.path, e)} className="hover:text-white" />
              </div>
            ))}
          </div>

          {/* Zone 3: Offline Monaco Editor / DiffEditor / Unified Settings Editor */}
          <div className="flex-1 min-h-0 w-full overflow-hidden">
            {isSettingsTabActive && appSettings && defaultSettings ? (
              <SettingsEditorPane
                settings={appSettings}
                defaults={defaultSettings}
                squadCfg={squadCfg}
                skills={skillsList}
                envInfo={envInfo}
                aiToolsData={aiToolsData}
                settingsFile={settingsFile}
                initialSection={settingsSection}
                initialJsonMode={settingsJsonMode}
                onSaveSettings={saveUnifiedSettings}
                onRefreshEnv={refreshEnv}
                onSkillsUpdated={(next) => setSkillsList(next)}
                onNotify={notify}
              />
            ) : (
              <MonacoEditorPane
                tab={activeTab}
                activePatch={activePatch}
                jumpLine={jumpLine}
                hardfaultLine={hardfaultLine}
                diagnostics={workspace?.diagnostics || []}
                editorSettings={appSettings?.editor}
                cursorLine={cursor.line}
                onChange={(val) =>
                  setTabs((prev) => prev.map((t) => (t.path === activePath ? { ...t, content: val, dirty: true } : t)))
                }
                onSave={saveActive}
                onRollback={handleRollbackSnapshot}
                onAcceptPatch={handleAcceptPatch}
                onRejectPatch={handleRejectPatch}
                onCloseDiff={() => setActivePatch(null)}
                onCursorMove={(line, col) => setCursor({ line, col })}
                onJumpLine={(line) => setJumpLine({ line, nonce: Date.now() })}
              />
            )}
          </div>

          {/* Zone 4: Bottom Panel (VOFA+ / Terminal / Serial / Problems) */}
          {layout.showBottom && (
            <>
              <div
                onPointerDown={(e) => startSashDrag('bottom', e)}
                onDoubleClick={() => setLayout((l) => ({ ...l, bottomH: DEFAULT_LAYOUT.bottomH }))}
                className="h-1 cursor-row-resize bg-transparent hover:bg-[#007acc] active:bg-[#007acc] transition-colors shrink-0"
                title="拖拽调整高度（双击复位）"
              />
              <div style={{ height: layout.bottomH }} className="border-t border-[#333337] flex flex-col shrink-0 bg-[#181818]">
                <div className="h-7 px-2 bg-[#252526] border-b border-[#333337] flex items-center gap-4 text-[11px] shrink-0">
                  <button onClick={() => setBottomTab('scope')} className={`h-full flex items-center gap-1 border-b-2 ${bottomTab === 'scope' ? 'border-[#007acc] text-white' : 'border-transparent text-[#888]'}`}>
                    <Activity size={12} /> VOFA+ 实时示波器
                  </button>
                  <button onClick={() => setBottomTab('terminal')} className={`h-full flex items-center gap-1 border-b-2 ${bottomTab === 'terminal' ? 'border-[#007acc] text-white' : 'border-transparent text-[#888]'}`}>
                    <TerminalSquare size={12} /> 终端 Terminal
                  </button>
                  <button onClick={() => setBottomTab('serial')} className={`h-full flex items-center gap-1 border-b-2 ${bottomTab === 'serial' ? 'border-[#007acc] text-white' : 'border-transparent text-[#888]'}`}>
                    <Terminal size={12} /> 串口黑匣子 ({logs.length})
                  </button>
                  <button onClick={() => setBottomTab('problems')} className={`h-full flex items-center gap-1 border-b-2 ${bottomTab === 'problems' ? 'border-[#007acc] text-white' : 'border-transparent text-[#888]'}`}>
                    <AlertCircle size={12} /> 问题与故障 ({problemCount})
                  </button>
                </div>
                <div className="flex-1 min-h-0 overflow-hidden">
                  {bottomTab === 'scope' && (
                    <OscilloscopePane
                      samples={samples}
                      serialStatus={serialStatus}
                      onCaptureAnalyze={handleCaptureAnalyze}
                      onSendCmd={sendSerial}
                      onEstop={triggerEstop}
                      lastCapture={lastCapture}
                      capturing={capturing}
                    />
                  )}
                  {bottomTab === 'terminal' && (
                    <TerminalPane workspaceRoot={workspace?.root || ''} onRunBuild={() => { handleBuild() }} />
                  )}
                  {bottomTab === 'serial' && (
                    <div className="h-full overflow-y-auto p-2 font-mono text-[11px] space-y-0.5 bg-[#141416]">
                      {logs.map((l, i) => (
                        <div key={i} className={l.level === 'error' ? 'text-rose-400' : l.level === 'ok' ? 'text-emerald-400' : l.level === 'tx' ? 'text-sky-400' : 'text-[#bbb]'}>
                          {l.text}
                        </div>
                      ))}
                    </div>
                  )}
                  {bottomTab === 'problems' && (
                    <div className="h-full overflow-y-auto p-2 text-xs space-y-1.5">
                      {workspace?.hardfault_marker && (
                        <div
                          onClick={() => openFile(workspace.hardfault_marker!.file, workspace.hardfault_marker!.line)}
                          className="p-2 rounded bg-rose-950/50 border border-rose-700/50 cursor-pointer hover:bg-rose-900/40"
                        >
                          <div className="text-rose-300 font-semibold">[HardFault] {workspace.hardfault_marker.file}:{workspace.hardfault_marker.line}</div>
                          <div className="text-[#ddd] text-[11px]">{workspace.hardfault_marker.message}</div>
                        </div>
                      )}
                      {(workspace?.diagnostics || []).map((d: any, i: number) => (
                        <div
                          key={i}
                          onClick={() => d.file && openFile(String(d.file).replace(/\\/g, '/'), Number(d.line) || 1)}
                          className="p-1.5 rounded bg-[#23201b] border border-[#52462e] cursor-pointer hover:bg-[#2d2820]"
                        >
                          <div className={d.severity === 'error' ? 'text-rose-300 font-medium' : 'text-amber-300 font-medium'}>
                            [GCC {d.severity}] {d.file}:{d.line}:{d.col || 1}
                          </div>
                          <div className="text-[#ccc] text-[11px]">{d.message}</div>
                        </div>
                      ))}
                      {!problemCount && (
                        <div className="text-[#777] p-2">当前无未处理的编译报错或崩溃定位标记。</div>
                      )}
                    </div>
                  )}
                </div>
              </div>
            </>
          )}
        </div>

        {/* Zone 5: Right AI Squad Cockpit */}
        {layout.showRight && (
          <>
            <div
              onPointerDown={(e) => startSashDrag('right', e)}
              onDoubleClick={() => setLayout((l) => ({ ...l, rightW: DEFAULT_LAYOUT.rightW }))}
              className="w-1 cursor-col-resize bg-transparent hover:bg-[#007acc] active:bg-[#007acc] transition-colors shrink-0"
              title="拖拽调整宽度（双击复位）"
            />
            <div style={{ width: layout.rightW }} className="shrink-0 min-h-0">
              <RightAgentCockpit
                config={squadCfg}
                activeFile={activeTab && activeTab.path !== SETTINGS_TAB_PATH ? activeTab.path : undefined}
                activeCode={activeTab && activeTab.path !== SETTINGS_TAB_PATH ? activeTab.content : undefined}
                serialStatus={serialStatus}
                onOpenSettings={(sec) => openSettings(sec || 'ai_models', false)}
                onOpenPatch={(p) => setActivePatch(p)}
                onToggleGuardrail={handleToggleGuardrail}
                onResetEstop={handleResetEstop}
                onJumpTo={(loc) => {
                  setWorkspace((w) => (w ? { ...w, hardfault_marker: { file: loc.file, line: loc.line, message: loc.message || 'HardFault' } } : w))
                  openFile(loc.file, loc.line)
                }}
                onArtifact={handleArtifact}
              />
            </div>
          </>
        )}
      </div>

      {/* VS Code Status Bar (interactive quick-jump items) */}
      <div className="h-6 bg-[#007acc] text-white text-[11px] px-3 flex items-center justify-between shrink-0">
        <div className="flex items-center gap-4">
          <button onClick={() => openSettings('toolchains', false)} className="hover:underline" title="打开工具链与外部 EDA 设置">
            {workspace?.mcu_name || 'STM32F407VGTx'}
          </button>
          <button onClick={() => openSettings('serial', false)} className="hover:underline" title="打开串口与 VOFA+ 示波器设置">
            {serialStatus?.port || 'SIM-STM32-FOC'} @ {serialStatus?.baudrate || 921600}
          </button>
          <button onClick={() => openSettings('ai_skills_mcp', false)} className="hover:underline" title="打开 AI 技能、护栏与 MCP 设置">
            MCP 接口: /mcp 在线
          </button>
        </div>
        <div className="flex items-center gap-4">
          <button onClick={() => openSettings('ai_models', false)} className="hover:underline" title="打开 AI 战队与多模型设置">
            {squadCfg?.api_key_configured ? 'AI: 已配加密密钥' : 'AI: 零Key本地模式'}
          </button>
          <button onClick={() => setLayout((l) => ({ ...l, showBottom: !l.showBottom }))} className="hover:underline">
            {layout.showBottom ? '隐藏底栏' : '展开底栏'}
          </button>
          <span>行 {cursor.line}, 列 {cursor.col}</span>
          <button onClick={() => openSettings('editor', false)} className="uppercase font-semibold hover:underline" title="打开文本编辑器与编码设置">
            {activeTab && activeTab.path !== SETTINGS_TAB_PATH ? activeTab.encoding : 'UTF-8'}
          </button>
          <button onClick={() => openSettings('toolchains', false)} className="hover:underline">
            {envInfo?.ngspice?.ok ? 'ngspice-47 ✓' : 'ngspice 缺失'}
          </button>
        </div>
      </div>

      {/* Unified QuickInput Modal (Ctrl+P / @ / >) */}
      <QuickInputModal
        open={quickOpen}
        initialPrefix={quickPrefix}
        files={allFiles}
        symbols={activeTab?.symbols || []}
        commands={commands}
        onClose={() => setQuickOpen(false)}
        onSelectFile={(p) => openFile(p)}
        onSelectSymbol={(ln) => setJumpLine({ line: ln, nonce: Date.now() })}
        onRunCommand={(cmd) => cmd.action()}
      />

      {/* Requirement Decomposition & LCSC BOM Wizard Modal (M3) */}
      <RequirementWizardModal
        open={wizardOpen}
        onClose={() => setWizardOpen(false)}
        onCommitted={async ({ bom_path, patch }) => {
          await refreshWorkspace()
          if (patch) setActivePatch(patch)
          notify(`已导出 ${bom_path} 并提交 User/board_pinmux.h 待审补丁`)
        }}
      />

      {/* Fallback Folder Picker Modal (browser dev mode without pywebview window) */}
      {folderModal.open && (
        <div className="fixed inset-0 z-50 bg-black/55 flex items-center justify-center p-4" onClick={() => setFolderModal((m) => ({ ...m, open: false }))}>
          <div className="w-[520px] max-w-[95vw] bg-[#252526] border border-[#454545] rounded-md shadow-2xl p-4 space-y-3 text-xs" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between">
              <span className="font-semibold text-[#eee] flex items-center gap-1.5"><FolderOpen size={14} className="text-[#dcb67a]" /> 打开本地嵌入式工程目录</span>
              <button onClick={() => setFolderModal((m) => ({ ...m, open: false }))} className="text-[#999] hover:text-white"><X size={14} /></button>
            </div>
            <div className="flex gap-1.5">
              <input
                value={folderModal.input}
                onChange={(e) => setFolderModal((m) => ({ ...m, input: e.target.value }))}
                onKeyDown={(e) => e.key === 'Enter' && openFolderByPath(folderModal.input)}
                placeholder="输入工程目录绝对路径，例如 D:\STM32IDE_workspace\MyProject"
                className="flex-1 px-2.5 py-1.5 rounded bg-[#141416] border border-[#3c3c3c] outline-none focus:border-[#007acc]"
              />
              <button onClick={() => openFolderByPath(folderModal.input)} className="px-3 rounded bg-[#007acc] hover:bg-[#1a8cd8] text-white font-medium">
                打开
              </button>
            </div>
            <div className="space-y-1 max-h-52 overflow-y-auto">
              <div className="text-[10.5px] text-[#999]">最近与自动发现的工程</div>
              {folderModal.recent.map((rp) => (
                <button
                  key={rp}
                  onClick={() => openFolderByPath(rp)}
                  className="w-full text-left px-2.5 py-1.5 rounded bg-[#1e1e1e] hover:bg-[#2f3338] text-[#ddd] truncate font-mono text-[11px]"
                >
                  {rp}
                </button>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
