import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Activity, AlertCircle, Terminal, TerminalSquare, X } from 'lucide-react'
import { ideApi, mcuApi, serialApi, settingsApi, simEdaApi } from './api/client'
import { ActivityView, LeftSidebar } from './components/LeftSidebar'
import { MonacoEditorPane } from './components/MonacoEditorPane'
import { OscilloscopePane } from './components/OscilloscopePane'
import { QuickCommandItem, QuickFileItem, QuickInputModal } from './components/QuickInputModal'
import { RequirementWizardModal } from './components/RequirementWizardModal'
import { RightAgentCockpit } from './components/RightAgentCockpit'
import { SettingsEditorPane } from './components/SettingsEditorPane'
import { TerminalPane } from './components/TerminalPane'
import { ActivityBar, FolderPickerModal, PendingPatchesBar, WorkbenchStatusBar, WorkbenchTitleBar } from './components/workbench/WorkbenchChrome'
import { DEFAULT_LAYOUT, useWorkbenchLayout } from './hooks/useWorkbenchLayout'
import { AppSettings, CaptureResult, OpenTab, SerialLog, SerialSample, SettingsSectionId, SkillDetailItem, StagedPatch, WorkspaceData } from './types'

const SETTINGS_TAB_PATH = '__settings__'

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
  const [settingsFile, setSettingsFile] = useState('')
  const [settingsSection, setSettingsSection] = useState<SettingsSectionId>('ai_models')
  const [settingsJsonMode, setSettingsJsonMode] = useState(false)
  const [samples, setSamples] = useState<SerialSample[]>([])
  const [logs, setLogs] = useState<SerialLog[]>([])
  const [serialStatus, setSerialStatus] = useState<any>(null)
  const [lastCapture, setLastCapture] = useState<CaptureResult | null>(null)
  const [capturing, setCapturing] = useState(false)
  const [toast, setToast] = useState<string | null>(null)
  const [quickOpen, setQuickOpen] = useState(false)
  const [quickPrefix, setQuickPrefix] = useState<'' | '@' | '>'>('')
  const [wizardOpen, setWizardOpen] = useState(false)
  const [folderModal, setFolderModal] = useState<{ open: boolean; recent: string[]; input: string }>({ open: false, recent: [], input: '' })
  const samplesBuf = useRef<SerialSample[]>([])
  const scopeLimitRef = useRef(360)

  const notify = (msg: string) => {
    setToast(msg)
    setTimeout(() => setToast((t) => (t === msg ? null : t)), 3000)
  }

  const openSettings = useCallback((section: SettingsSectionId = 'ai_models', jsonMode = false) => {
    setActivePatch(null)
    setSettingsSection(section)
    setSettingsJsonMode(jsonMode)
    setTabs((prev) =>
      prev.some((t) => t.path === SETTINGS_TAB_PATH)
        ? prev
        : [...prev, { path: SETTINGS_TAB_PATH, name: '⚙ 设置', encoding: 'json', language: 'json', content: '', dirty: false, symbols: [] }],
    )
    setActivePath(SETTINGS_TAB_PATH)
  }, [])

  const openQuickInput = useCallback((prefix: '' | '@' | '>') => {
    setQuickPrefix(prefix)
    setQuickOpen(true)
  }, [])

  const { layout, setLayout, startSashDrag, resetLayout } = useWorkbenchLayout({ onOpenQuickInput: openQuickInput, onOpenSettings: openSettings })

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

  const saveUnifiedSettings = async (patch: any, opts?: { replaceAll?: boolean; resetKey?: string; squad?: any }) => {
    const res = await settingsApi.saveSettings({
      ...(Object.keys(patch || {}).length ? { settings: patch } : {}),
      ...(opts?.replaceAll ? { replace_all: true } : {}),
      ...(opts?.resetKey ? { reset_key: opts.resetKey } : {}),
      ...(opts?.squad ? { squad: opts.squad } : {}),
    })
    applySettingsResponse(res)
    if (res?.settings?.serial) {
      serialApi.getPorts().then((p) => { if (p?.status) setSerialStatus(p.status) }).catch(() => {})
    }
    return res
  }

  const refreshFiles = async () => {
    const r = await ideApi.listFiles().catch(() => null)
    if (r?.ok && Array.isArray(r.files)) setAllFiles(r.files)
  }

  const refreshWorkspace = async () => {
    const ws = await ideApi.getWorkspace()
    setWorkspace(ws)
    await refreshFiles()
    return ws
  }

  const openFile = async (path: string, line?: number) => {
    setActivePatch(null)
    if (tabs.some((t) => t.path === path)) {
      setActivePath(path)
      if (line) setJumpLine({ line, nonce: Date.now() })
      return
    }
    const r = await fetch(`/api/v1/ide/file?path=${encodeURIComponent(path)}`)
    if (!r.ok) return
    const f = await r.json()
    setTabs((prev) => (prev.some((t) => t.path === f.path) ? prev : [...prev, { path: f.path, name: f.name, encoding: f.encoding, language: f.language, content: f.content, dirty: false, symbols: f.symbols || [] }]))
    setActivePath(f.path)
    if (line) setJumpLine({ line, nonce: Date.now() })
  }

  useEffect(() => {
    Promise.all([
      ideApi.getWorkspace(),
      settingsApi.getEnv(),
      settingsApi.getTools(),
      settingsApi.getSquadConfig(),
      settingsApi.getSettings().catch(() => null),
    ]).then(([ws, env, tools, cfg, unified]) => {
      setWorkspace(ws)
      setEnvInfo(env)
      setAiToolsData(tools)
      setSquadCfg(cfg)
      if (unified?.ok) {
        applySettingsResponse(unified)
        if (unified.settings?.workbench?.defaultBottomTab) setBottomTab(unified.settings.workbench.defaultBottomTab)
      }
      refreshFiles()
      openFile('User/main.c')
    }).catch(() => {})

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
        if (msg.logs?.length) setLogs((prev) => [...prev, ...msg.logs].slice(-200))
      } catch {}
    }
    return () => sock.close()
  }, [])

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
    if (!activeTab || activeTab.path === SETTINGS_TAB_PATH) return
    const r = await ideApi.saveFile(activeTab.path, activeTab.content, activeTab.encoding)
    if (r.ok) {
      setTabs((prev) => prev.map((t) => (t.path === activeTab.path ? { ...t, dirty: false, symbols: r.symbols || t.symbols } : t)))
      notify(`已按 ${r.encoding.toUpperCase()} 无损保存 ${activeTab.name}`)
    }
  }

  const handleOpenProject = async () => {
    const res = await ideApi.openFolder({ native_dialog: true })
    if (res.ok && res.workspace) {
      setWorkspace(res.workspace); setTabs([]); setActivePath(null); setActivePatch(null); refreshFiles()
      notify(`已打开工程：${res.workspace.name}`)
    } else if (res.needs_path_modal) {
      setFolderModal({ open: true, recent: res.recent || [], input: res.current || '' })
    }
  }

  const openFolderByPath = async (folderPath: string) => {
    const clean = folderPath.trim()
    if (!clean) return
    const res = await ideApi.openFolder({ path: clean })
    if (res.ok && res.workspace) {
      setFolderModal((m) => ({ ...m, open: false }))
      setWorkspace(res.workspace); setTabs([]); setActivePath(null); setActivePatch(null); refreshFiles()
      notify(`已切换工程：${res.workspace.name}`)
    } else notify(res.detail || '打开目录失败')
  }

  const handleBuild = async () => {
    const res = await mcuApi.build()
    setWorkspace((w) => (w ? { ...w, diagnostics: res.diagnostics || [] } : w))
    if (res.diagnostics?.length) setBottomTab('problems')
    notify(res.ok ? '编译检查通过 ✓' : `编译检查发现 ${res.diagnostics?.length || 0} 项诊断`)
    return res
  }

  const handleCaptureAnalyze = async (stimulusCmd?: string) => {
    setCapturing(true)
    try {
      const res = await serialApi.capture(1200, stimulusCmd || 'step 1400', 120)
      setLastCapture(res)
      if (res.ok) notify(`抓数完成：${res.samples} 点，超调 ${res.step_response?.overshoot_pct ?? 0}%`)
    } finally { setCapturing(false) }
  }

  const handleRollbackSnapshot = async () => {
    if (!activeTab || activeTab.path === SETTINGS_TAB_PATH) return
    const latest = (await ideApi.listSnapshots(activeTab.path))?.snapshots?.[0]
    if (!latest) return notify(`${activeTab.name} 暂无可用备份快照`)
    const restored = await ideApi.restoreSnapshot(latest.snapshot_id, activeTab.path)
    if (restored.ok) {
      setTabs((prev) => prev.map((t) => (t.path === activeTab.path ? { ...t, content: restored.content, encoding: restored.encoding, dirty: false, symbols: restored.symbols || t.symbols } : t)))
      notify(`已从快照回滚 ${activeTab.name} (${restored.encoding.toUpperCase()})`)
    }
  }

  const handleAcceptPatch = async (patchId: string) => {
    const res = await ideApi.acceptPatch(patchId)
    if (res.ok && res.saved) {
      const savedPath = res.saved.path
      await refreshWorkspace()
      if (activePatch?.patch_id === patchId) {
        const proposed = activePatch.proposed_content
        setTabs((prev) => (prev.some((t) => t.path === savedPath) ? prev.map((t) => (t.path === savedPath ? { ...t, content: proposed, dirty: false, symbols: res.saved.symbols || t.symbols } : t)) : prev))
        setActivePatch(null)
        await openFile(savedPath)
      }
      notify(`已接受补丁并写入 ${savedPath}`)
    }
  }

  const handleAcceptAll = async () => {
    if (appSettings?.workbench?.confirmAcceptAllPatches && !window.confirm(`确认一次性接受全部 ${pendingPatches.length} 个 AI 补丁并写入磁盘吗？`)) return
    const res = await ideApi.acceptAllPatches()
    setActivePatch(null); await refreshWorkspace(); notify(`已批量接受 ${res.count || 0} 个 AI 补丁`)
  }

  const handleDecodeFault = async () => {
    const res = await mcuApi.decodeFault()
    if (res.source_location) {
      setWorkspace((w) => (w ? { ...w, hardfault_marker: { file: res.source_location.file, line: res.source_location.line, message: res.summary } } : w))
      await openFile(res.source_location.file, res.source_location.line)
    }
    return res
  }

  const pendingPatches = useMemo(() => (workspace?.patches || []).filter((p) => p.status === 'pending'), [workspace?.patches])
  const commands: QuickCommandItem[] = useMemo(() => [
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
    { id: 'reset_layout', label: '视图: 重置工作台默认分屏尺寸', action: resetLayout },
  ], [workspace, activeTab, openSettings, resetLayout])

  const hardfaultLine = workspace?.hardfault_marker && activeTab && workspace.hardfault_marker.file === activeTab.path ? workspace.hardfault_marker.line : null
  const problemCount = (workspace?.hardfault_marker ? 1 : 0) + (workspace?.diagnostics?.length || 0)
  const uiScale = appSettings?.workbench?.uiFontScale ?? 100

  return (
    <div className="h-screen w-screen flex flex-col bg-[#181818] text-[#cccccc] overflow-hidden" style={uiScale !== 100 ? { fontSize: `${uiScale}%` } : undefined}>
      <WorkbenchTitleBar
        workspaceName={workspace?.name}
        toast={toast}
        isEstop={Boolean(serialStatus?.emergency_stopped)}
        onOpenProject={handleOpenProject}
        onOpenWizard={() => setWizardOpen(true)}
        onOpenQuickSearch={() => openQuickInput('')}
        onOpenSettings={(s) => openSettings(s, false)}
        onResetEstop={async () => { setSerialStatus(await serialApi.resetEstop()); notify('已解除全局急停锁定') }}
        onTriggerEstop={async () => { setSerialStatus(await serialApi.estop()); notify('已触发全局急停（目标归零，阻断 AI 写入）') }}
      />

      <div className="flex-1 flex min-h-0 overflow-hidden">
        <ActivityBar
          activity={activity}
          showLeft={layout.showLeft}
          settingsActive={isSettingsTabActive}
          onSelect={(id) => (activity === id && layout.showLeft ? setLayout((l) => ({ ...l, showLeft: false })) : (setActivity(id), setLayout((l) => ({ ...l, showLeft: true }))))}
          onOpenSettings={() => openSettings('ai_models', false)}
        />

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
                onFlash={mcuApi.flash}
                onDecodeFault={handleDecodeFault}
                onRunSpice={simEdaApi.runSpice}
                onCalcStackup={simEdaApi.calcStackup}
                onAuditEda={simEdaApi.auditEda}
                onSearch={async (q) => (await ideApi.search(q)).hits || []}
              />
            </div>
            <div onPointerDown={(e) => startSashDrag('left', e)} onDoubleClick={() => setLayout((l) => ({ ...l, leftW: DEFAULT_LAYOUT.leftW }))} className="w-1 cursor-col-resize bg-transparent hover:bg-[#007acc] shrink-0" title="拖拽调整宽度（双击复位）" />
          </>
        )}

        <div className="flex-1 flex flex-col min-w-0 min-h-0 overflow-hidden">
          {pendingPatches.length > 0 && (
            <PendingPatchesBar
              patches={pendingPatches}
              activePatchId={activePatch?.patch_id}
              onSelect={setActivePatch}
              onAcceptAll={handleAcceptAll}
              onRejectAll={async () => { const res = await ideApi.rejectAllPatches(); setActivePatch(null); await refreshWorkspace(); notify(`已批量拒绝 ${res.count || 0} 个 AI 补丁`) }}
            />
          )}

          <div className="h-8 bg-[#252526] border-b border-[#333337] flex items-center overflow-x-auto shrink-0">
            {tabs.map((t) => (
              <div key={t.path} onClick={() => { setActivePatch(null); setActivePath(t.path) }} className={`h-full px-3 flex items-center gap-2 cursor-pointer border-r border-[#333337] text-xs shrink-0 ${!activePatch && activePath === t.path ? 'bg-[#1e1e1e] text-white border-t-2 border-t-[#007acc]' : 'bg-[#2d2d2d] text-[#969696] hover:bg-[#262626]'}`}>
                <span>{t.name}{t.dirty ? ' ●' : ''}</span>
                <X size={12} onClick={(e) => closeTab(t.path, e)} className="hover:text-white" />
              </div>
            ))}
          </div>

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
                onRefreshEnv={async () => setEnvInfo(await settingsApi.getEnv(true))}
                onSkillsUpdated={setSkillsList}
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
                onChange={(val) => setTabs((prev) => prev.map((t) => (t.path === activePath ? { ...t, content: val, dirty: true } : t)))}
                onSave={saveActive}
                onRollback={handleRollbackSnapshot}
                onAcceptPatch={handleAcceptPatch}
                onRejectPatch={async (pid) => { await ideApi.rejectPatch(pid); if (activePatch?.patch_id === pid) setActivePatch(null); await refreshWorkspace(); notify('已拒绝该 AI 补丁') }}
                onCloseDiff={() => setActivePatch(null)}
                onCursorMove={(line, col) => setCursor({ line, col })}
                onJumpLine={(line) => setJumpLine({ line, nonce: Date.now() })}
              />
            )}
          </div>

          {layout.showBottom && (
            <>
              <div onPointerDown={(e) => startSashDrag('bottom', e)} onDoubleClick={() => setLayout((l) => ({ ...l, bottomH: DEFAULT_LAYOUT.bottomH }))} className="h-1 cursor-row-resize bg-transparent hover:bg-[#007acc] shrink-0" title="拖拽调整高度（双击复位）" />
              <div style={{ height: layout.bottomH }} className="border-t border-[#333337] flex flex-col shrink-0 bg-[#181818]">
                <div className="h-7 px-2 bg-[#252526] border-b border-[#333337] flex items-center gap-4 text-[11px] shrink-0">
                  <button onClick={() => setBottomTab('scope')} className={`h-full flex items-center gap-1 border-b-2 ${bottomTab === 'scope' ? 'border-[#007acc] text-white' : 'border-transparent text-[#888]'}`}><Activity size={12} /> VOFA+ 实时示波器</button>
                  <button onClick={() => setBottomTab('terminal')} className={`h-full flex items-center gap-1 border-b-2 ${bottomTab === 'terminal' ? 'border-[#007acc] text-white' : 'border-transparent text-[#888]'}`}><TerminalSquare size={12} /> 终端 Terminal</button>
                  <button onClick={() => setBottomTab('serial')} className={`h-full flex items-center gap-1 border-b-2 ${bottomTab === 'serial' ? 'border-[#007acc] text-white' : 'border-transparent text-[#888]'}`}><Terminal size={12} /> 串口黑匣子 ({logs.length})</button>
                  <button onClick={() => setBottomTab('problems')} className={`h-full flex items-center gap-1 border-b-2 ${bottomTab === 'problems' ? 'border-[#007acc] text-white' : 'border-transparent text-[#888]'}`}><AlertCircle size={12} /> 问题与故障 ({problemCount})</button>
                </div>
                <div className="flex-1 min-h-0 overflow-hidden">
                  {bottomTab === 'scope' && <OscilloscopePane samples={samples} serialStatus={serialStatus} onCaptureAnalyze={handleCaptureAnalyze} onSendCmd={(cmd) => serialApi.send(cmd)} onEstop={async () => { setSerialStatus(await serialApi.estop()); notify('已触发全局急停') }} lastCapture={lastCapture} capturing={capturing} />}
                  {bottomTab === 'terminal' && <TerminalPane workspaceRoot={workspace?.root || ''} onRunBuild={() => { handleBuild() }} />}
                  {bottomTab === 'serial' && <div className="h-full overflow-y-auto p-2 font-mono text-[11px] space-y-0.5 bg-[#141416]">{logs.map((l, i) => <div key={i} className={l.level === 'error' ? 'text-rose-400' : l.level === 'ok' ? 'text-emerald-400' : l.level === 'tx' ? 'text-sky-400' : 'text-[#bbb]'}>{l.text}</div>)}</div>}
                  {bottomTab === 'problems' && (
                    <div className="h-full overflow-y-auto p-2 text-xs space-y-1.5">
                      {workspace?.hardfault_marker && <div onClick={() => openFile(workspace.hardfault_marker!.file, workspace.hardfault_marker!.line)} className="p-2 rounded bg-rose-950/50 border border-rose-700/50 cursor-pointer hover:bg-rose-900/40"><div className="text-rose-300 font-semibold">[HardFault] {workspace.hardfault_marker.file}:{workspace.hardfault_marker.line}</div><div className="text-[#ddd] text-[11px]">{workspace.hardfault_marker.message}</div></div>}
                      {(workspace?.diagnostics || []).map((d: any, i: number) => <div key={i} onClick={() => d.file && openFile(String(d.file).replace(/\\/g, '/'), Number(d.line) || 1)} className="p-1.5 rounded bg-[#23201b] border border-[#52462e] cursor-pointer hover:bg-[#2d2820]"><div className={d.severity === 'error' ? 'text-rose-300 font-medium' : 'text-amber-300 font-medium'}>[GCC {d.severity}] {d.file}:{d.line}:{d.col || 1}</div><div className="text-[#ccc] text-[11px]">{d.message}</div></div>)}
                      {!problemCount && <div className="text-[#777] p-2">当前无未处理的编译报错或崩溃定位标记。</div>}
                    </div>
                  )}
                </div>
              </div>
            </>
          )}
        </div>

        {layout.showRight && (
          <>
            <div onPointerDown={(e) => startSashDrag('right', e)} onDoubleClick={() => setLayout((l) => ({ ...l, rightW: DEFAULT_LAYOUT.rightW }))} className="w-1 cursor-col-resize bg-transparent hover:bg-[#007acc] shrink-0" title="拖拽调整宽度（双击复位）" />
            <div style={{ width: layout.rightW }} className="shrink-0 min-h-0">
              <RightAgentCockpit
                config={squadCfg}
                activeFile={activeTab && activeTab.path !== SETTINGS_TAB_PATH ? activeTab.path : undefined}
                activeCode={activeTab && activeTab.path !== SETTINGS_TAB_PATH ? activeTab.content : undefined}
                serialStatus={serialStatus}
                onOpenSettings={(sec) => openSettings(sec || 'ai_models', false)}
                onOpenPatch={setActivePatch}
                onToggleGuardrail={async (allowed) => { setSerialStatus(await serialApi.setGuardrail(allowed)); notify(allowed ? '已开启 AI 自动实验激励权限' : '已锁定 AI 自动实验激励') }}
                onResetEstop={async () => { setSerialStatus(await serialApi.resetEstop()); notify('已解除全局急停锁定') }}
                onJumpTo={(loc) => { setWorkspace((w) => (w ? { ...w, hardfault_marker: { file: loc.file, line: loc.line, message: loc.message || 'HardFault' } } : w)); openFile(loc.file, loc.line) }}
                onArtifact={(a) => {
                  if (a.kind === 'capture' && a.data?.ok) setLastCapture(a.data)
                  else if (a.kind === 'jump_to' && a.data?.file) { setWorkspace((w) => (w ? { ...w, hardfault_marker: { file: a.data.file, line: a.data.line, message: 'HardFault' } } : w)); openFile(a.data.file, a.data.line) }
                  else if (a.kind === 'patch') refreshWorkspace()
                  settingsApi.getTools().then(setAiToolsData).catch(() => {})
                }}
              />
            </div>
          </>
        )}
      </div>

      <WorkbenchStatusBar
        mcuName={workspace?.mcu_name}
        port={serialStatus?.port}
        baudrate={serialStatus?.baudrate}
        apiKeyConfigured={squadCfg?.api_key_configured}
        showBottom={layout.showBottom}
        cursor={cursor}
        encoding={activeTab && activeTab.path !== SETTINGS_TAB_PATH ? activeTab.encoding : 'UTF-8'}
        ngspiceOk={envInfo?.ngspice?.ok}
        onOpenSettings={(s) => openSettings(s, false)}
        onToggleBottom={() => setLayout((l) => ({ ...l, showBottom: !l.showBottom }))}
      />

      <QuickInputModal open={quickOpen} initialPrefix={quickPrefix} files={allFiles} symbols={activeTab?.symbols || []} commands={commands} onClose={() => setQuickOpen(false)} onSelectFile={(p) => openFile(p)} onSelectSymbol={(ln) => setJumpLine({ line: ln, nonce: Date.now() })} onRunCommand={(cmd) => cmd.action()} />
      <RequirementWizardModal open={wizardOpen} onClose={() => setWizardOpen(false)} onCommitted={async ({ bom_path, patch }) => { await refreshWorkspace(); if (patch) setActivePatch(patch); notify(`已导出 ${bom_path} 并提交 User/board_pinmux.h 待审补丁`) }} />
      <FolderPickerModal open={folderModal.open} recent={folderModal.recent} input={folderModal.input} onInputChange={(v) => setFolderModal((m) => ({ ...m, input: v }))} onClose={() => setFolderModal((m) => ({ ...m, open: false }))} onOpenPath={openFolderByPath} />
    </div>
  )
}
