import React, { useEffect, useRef, useState } from 'react'
import {
  Files, Search, Cpu, Zap, PlugZap, Wrench, X, Terminal, Activity, AlertCircle,
  Lightbulb, OctagonX,
} from 'lucide-react'
import { ActivityView, LeftSidebar } from './components/LeftSidebar'
import { MonacoEditorPane } from './components/MonacoEditorPane'
import { OscilloscopePane } from './components/OscilloscopePane'
import { RightAgentCockpit } from './components/RightAgentCockpit'
import { CaptureResult, OpenTab, SerialLog, SerialSample, StagedPatch, WorkspaceData } from './types'

export default function App() {
  const [activity, setActivity] = useState<ActivityView>('explorer')
  const [workspace, setWorkspace] = useState<WorkspaceData | null>(null)
  const [tabs, setTabs] = useState<OpenTab[]>([])
  const [activePath, setActivePath] = useState<string | null>(null)
  const [activePatch, setActivePatch] = useState<StagedPatch | null>(null)
  const [jumpLine, setJumpLine] = useState<{ line: number; nonce: number } | null>(null)
  const [cursor, setCursor] = useState({ line: 1, col: 1 })
  const [bottomTab, setBottomTab] = useState<'scope' | 'serial' | 'problems'>('scope')
  const [envInfo, setEnvInfo] = useState<any>(null)
  const [aiToolsData, setAiToolsData] = useState<any>(null)
  const [squadCfg, setSquadCfg] = useState<any>(null)
  const [samples, setSamples] = useState<SerialSample[]>([])
  const [logs, setLogs] = useState<SerialLog[]>([])
  const [serialStatus, setSerialStatus] = useState<any>(null)
  const [lastCapture, setLastCapture] = useState<CaptureResult | null>(null)
  const [capturing, setCapturing] = useState(false)
  const [toast, setToast] = useState<string | null>(null)
  const samplesBuf = useRef<SerialSample[]>([])

  const notify = (msg: string) => {
    setToast(msg)
    setTimeout(() => setToast((t) => (t === msg ? null : t)), 2800)
  }

  const refreshAll = async () => {
    const [ws, env, tools, cfg] = await Promise.all([
      fetch('/api/v1/ide/workspace').then((r) => r.json()),
      fetch('/api/v1/env').then((r) => r.json()),
      fetch('/api/v1/ai/tools').then((r) => r.json()),
      fetch('/api/v1/squad/config').then((r) => r.json()),
    ])
    setWorkspace(ws)
    setEnvInfo(env)
    setAiToolsData(tools)
    setSquadCfg(cfg)
    // Open demo GBK main.c automatically on startup!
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
          samplesBuf.current = [...samplesBuf.current, ...incoming].slice(-360)
          setSamples(samplesBuf.current)
        }
        if (msg.logs && msg.logs.length) {
          setLogs((prev) => [...prev, ...msg.logs].slice(-200))
        }
      } catch {}
    }
    return () => sock.close()
  }, [])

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
      fetch('/api/v1/ide/workspace').then((r) => r.json()).then(setWorkspace).catch(() => {})
    }
    refreshToolsMeta()
  }

  const handleAcceptPatch = async (patchId: string) => {
    const res = await fetch(`/api/v1/ide/patches/${patchId}/accept`, { method: 'POST' }).then((r) => r.json())
    if (res.ok && activePatch) {
      setTabs((prev) =>
        prev.map((t) => (t.path === activePatch.rel_path ? { ...t, content: activePatch.proposed_content, dirty: false, symbols: res.saved?.symbols || t.symbols } : t)),
      )
      setActivePath(activePatch.rel_path)
      setActivePatch(null)
      notify(`已接受补丁并按原编码写入 ${res.saved?.path}`)
    }
  }

  const handleRejectPatch = async (patchId: string) => {
    await fetch(`/api/v1/ide/patches/${patchId}/reject`, { method: 'POST' })
    setActivePatch(null)
    notify('已拒绝该 AI 补丁')
  }

  const handleDecodeFault = async () => {
    const res = await fetch('/api/v1/mcu/decode_fault', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }).then((r) => r.json())
    if (res.source_location) {
      setWorkspace((w) => (w ? { ...w, hardfault_marker: { file: res.source_location.file, line: res.source_location.line, message: res.summary } } : w))
      await openFile(res.source_location.file, res.source_location.line)
    }
    return res
  }

  const hardfaultLine =
    workspace?.hardfault_marker && activeTab && workspace.hardfault_marker.file === activeTab.path
      ? workspace.hardfault_marker.line
      : null

  const actBtn = (id: ActivityView, icon: React.ReactNode, title: string) => (
    <button
      onClick={() => setActivity(id)}
      title={title}
      className={`w-11 h-11 flex items-center justify-center relative hover:text-white ${
        activity === id ? 'text-white border-l-2 border-[#007acc]' : 'text-[#858585]'
      }`}
    >
      {icon}
    </button>
  )

  return (
    <div className="h-screen w-screen flex flex-col bg-[#181818] text-[#cccccc] overflow-hidden">
      {/* Title Bar */}
      <div className="h-8 bg-[#1f1f23] border-b border-[#333337] flex items-center justify-between px-3 text-xs shrink-0">
        <div className="flex items-center gap-2 font-semibold text-[#e6e6e6]">
          <Lightbulb size={14} className="text-[#ffd23f]" />
          <span>点灯大师 (BlinkMaster)</span>
          <span className="text-[10px] font-normal px-1.5 py-0.2 rounded bg-[#007acc]/25 text-[#4fc1ff]">VS Code 工作台 + Keil 双模</span>
        </div>
        <div className="flex items-center gap-2">
          {toast && <span className="px-2 py-0.5 rounded bg-emerald-700/40 text-emerald-200 text-[11px]">{toast}</span>}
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

      {/* Main 5-Zone Workbench */}
      <div className="flex-1 flex min-h-0 overflow-hidden">
        {/* Zone 1: Activity Bar */}
        <div className="w-11 bg-[#181818] border-r border-[#333337] flex flex-col items-center shrink-0">
          {actBtn('explorer', <Files size={19} />, '工程资源管理器 (VS Code / Keil)')}
          {actBtn('search', <Search size={19} />, '全局搜索')}
          {actBtn('mcu', <Cpu size={19} />, 'MCU 构建 / 烧录 / HardFault')}
          {actBtn('eda_spice', <Zap size={19} />, 'libngspice 仿真 & 嘉立创叠层 / EDA 审查')}
          {actBtn('mcp', <PlugZap size={19} />, 'AI 自动抓数接口 & MCP Server')}
          {actBtn('env', <Wrench size={19} />, '首启环境体检与依赖管家')}
        </div>

        {/* Zone 2: Primary Left Sidebar */}
        <div className="w-64 shrink-0 min-h-0">
          <LeftSidebar
            view={activity}
            workspace={workspace}
            symbols={activeTab?.symbols || []}
            envInfo={envInfo}
            aiToolsData={aiToolsData}
            onOpenFile={openFile}
            onJumpLine={(line) => setJumpLine({ line, nonce: Date.now() })}
            onBuild={async () => fetch('/api/v1/mcu/build', { method: 'POST' }).then((r) => r.json())}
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

        {/* Center Column: Zone 3 (Editor) + Zone 4 (Bottom Panel) */}
        <div className="flex-1 flex flex-col min-w-0 min-h-0 overflow-hidden">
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

          {/* Zone 3: Offline Monaco Editor / DiffEditor */}
          <div className="flex-1 min-h-0 w-full overflow-hidden">
            <MonacoEditorPane
              tab={activeTab}
              activePatch={activePatch}
              jumpLine={jumpLine}
              hardfaultLine={hardfaultLine}
              onChange={(val) =>
                setTabs((prev) => prev.map((t) => (t.path === activePath ? { ...t, content: val, dirty: true } : t)))
              }
              onSave={saveActive}
              onRollback={handleRollbackSnapshot}
              onAcceptPatch={handleAcceptPatch}
              onRejectPatch={handleRejectPatch}
              onCloseDiff={() => setActivePatch(null)}
              onCursorMove={(line, col) => setCursor({ line, col })}
            />
          </div>

          {/* Zone 4: Bottom Panel (VOFA+ Oscilloscope / Serial / Problems) */}
          <div className="h-60 border-t border-[#333337] flex flex-col shrink-0 bg-[#181818]">
            <div className="h-7 px-2 bg-[#252526] border-b border-[#333337] flex items-center gap-4 text-[11px]">
              <button onClick={() => setBottomTab('scope')} className={`h-full flex items-center gap-1 border-b-2 ${bottomTab === 'scope' ? 'border-[#007acc] text-white' : 'border-transparent text-[#888]'}`}>
                <Activity size={12} /> VOFA+ 实时示波器 (uPlot)
              </button>
              <button onClick={() => setBottomTab('serial')} className={`h-full flex items-center gap-1 border-b-2 ${bottomTab === 'serial' ? 'border-[#007acc] text-white' : 'border-transparent text-[#888]'}`}>
                <Terminal size={12} /> 串口黑匣子日志 ({logs.length})
              </button>
              <button onClick={() => setBottomTab('problems')} className={`h-full flex items-center gap-1 border-b-2 ${bottomTab === 'problems' ? 'border-[#007acc] text-white' : 'border-transparent text-[#888]'}`}>
                <AlertCircle size={12} /> 问题与故障 ({workspace?.hardfault_marker ? 1 : 0})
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
                <div className="h-full overflow-y-auto p-2 text-xs">
                  {workspace?.hardfault_marker ? (
                    <div
                      onClick={() => openFile(workspace.hardfault_marker!.file, workspace.hardfault_marker!.line)}
                      className="p-2 rounded bg-rose-950/50 border border-rose-700/50 cursor-pointer hover:bg-rose-900/40"
                    >
                      <div className="text-rose-300 font-semibold">[HardFault] {workspace.hardfault_marker.file}:{workspace.hardfault_marker.line}</div>
                      <div className="text-[#ddd] text-[11px]">{workspace.hardfault_marker.message}</div>
                    </div>
                  ) : (
                    <div className="text-[#777] p-2">当前无未处理的编译报错或崩溃定位标记。</div>
                  )}
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Zone 5: Right AI Squad Cockpit */}
        <div className="w-80 shrink-0 min-h-0">
          <RightAgentCockpit
            config={squadCfg}
            activeFile={activeTab?.path}
            activeCode={activeTab?.content}
            serialStatus={serialStatus}
            onSaveConfig={async (cfg) => {
              const saved = await fetch('/api/v1/squad/config', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(cfg) }).then((r) => r.json())
              setSquadCfg(saved)
              notify('多模型与加密凭据配置已保存')
            }}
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
      </div>

      {/* VS Code Status Bar */}
      <div className="h-6 bg-[#007acc] text-white text-[11px] px-3 flex items-center justify-between shrink-0">
        <div className="flex items-center gap-4">
          <span>{workspace?.mcu_name || 'STM32F407VGTx'}</span>
          <span>{serialStatus?.port || 'SIM-STM32-FOC'} @ {serialStatus?.baudrate || 921600}</span>
          <span>MCP 接口: /mcp 在线</span>
        </div>
        <div className="flex items-center gap-4">
          <span>行 {cursor.line}, 列 {cursor.col}</span>
          <span className="uppercase font-semibold">{activeTab?.encoding || 'UTF-8'}</span>
          <span>{envInfo?.ngspice?.ok ? 'ngspice-47 ✓' : 'ngspice 缺失'}</span>
        </div>
      </div>
    </div>
  )
}
