import React, { useEffect, useRef, useState } from 'react'
import {
  AlertTriangle, Bot, ClipboardList, Loader2, Lock, Send, Settings,
  ShieldCheck, Sparkles, Trash2, Zap,
} from 'lucide-react'
import { BlackboardState, SettingsSectionId, SquadRole, StagedPatch, ToolTraceCard } from '../types'
import { BlackboardDrawer, ChatMessageCard, ChatMsg } from './cockpit/ChatMessageCard'

interface Props {
  config: any
  activeFile?: string | null
  activeCode?: string | null
  serialStatus: any
  onOpenSettings: (section?: SettingsSectionId) => void
  onOpenPatch: (patch: StagedPatch) => void
  onToggleGuardrail: (allowed: boolean) => Promise<void>
  onResetEstop: () => Promise<void>
  onJumpTo: (loc: { file: string; line: number; message?: string }) => void
  onArtifact: (artifact: { kind: string; data: any }) => void
}

const INITIAL_MSG: ChatMsg = {
  id: 'welcome',
  role: 'assistant',
  speaker: '总工 Lead',
  text: '欢迎使用 **点灯大师 (BlinkMaster)**！五角色多轮 Tool-Calling 战队已就绪。\n\n按 **`Ctrl+,`** 可随时打开统一设置中心配置中转站、五角色模型与自定义 `SKILL.md` 技能。无需先配 API Key 亦可点击快捷指令体验零 Key 闭环。',
}

export const RightAgentCockpit: React.FC<Props> = ({
  config, activeFile, activeCode, serialStatus,
  onOpenSettings, onOpenPatch, onToggleGuardrail, onResetEstop, onJumpTo, onArtifact,
}) => {
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [selectedRole, setSelectedRole] = useState<string>('auto')
  const [showBlackboard, setShowBlackboard] = useState(false)
  const [blackboard, setBlackboard] = useState<BlackboardState | null>(null)
  const [expandedThinking, setExpandedThinking] = useState<Record<string, boolean>>({})
  const [messages, setMessages] = useState<ChatMsg[]>([INITIAL_MSG])
  const scrollRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    if (scrollRef.current) scrollRef.current.scrollTop = scrollRef.current.scrollHeight
  }, [messages, busy])

  const loadBlackboard = async () => {
    try {
      setBlackboard(await fetch('/api/v1/squad/blackboard').then((r) => r.json()))
    } catch {}
  }

  useEffect(() => {
    if (showBlackboard) loadBlackboard()
  }, [showBlackboard])

  const insertMention = (token: string) => {
    setInput((prev) => (prev && !prev.endsWith(' ') ? `${prev} ${token} ` : `${prev}${token} `))
  }

  const clearChat = async () => {
    if (busy) return
    await fetch('/api/v1/squad/clear', { method: 'POST' }).catch(() => {})
    setMessages([INITIAL_MSG])
  }

  const send = async (text: string, forceAutopilot = false) => {
    const clean = text.trim()
    if (!clean || busy) return
    setInput('')
    const asstId = `a_${Date.now()}`
    setMessages((m) => [
      ...m,
      { id: `u_${Date.now()}`, role: 'user', text: clean },
      { id: asstId, role: 'assistant', speaker: '调度中…', text: '', thinking: '', traces: [], patches: [], capture: null, jumpTo: null },
    ])
    setBusy(true)
    const patchMsg = (updater: (cur: ChatMsg) => ChatMsg) =>
      setMessages((prev) => prev.map((msg) => (msg.id === asstId ? updater(msg) : msg)))

    try {
      const resp = await fetch('/api/v1/squad/chat/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          prompt: clean,
          context: { role_id: selectedRole === 'auto' ? undefined : selectedRole, force_autopilot: forceAutopilot, active_file: activeFile || undefined, active_code: activeCode || undefined },
        }),
      })
      if (!resp.ok || !resp.body) {
        patchMsg((cur) => ({ ...cur, speaker: '系统错误', text: `请求失败: HTTP ${resp.status}` }))
        return
      }
      const reader = resp.body.getReader()
      const decoder = new TextDecoder('utf-8')
      let buffer = ''
      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        const frames = buffer.split('\n\n')
        buffer = frames.pop() || ''
        for (const frame of frames) {
          const dataLine = frame.split('\n').map((l) => l.trim()).find((l) => l.startsWith('data:'))
          if (!dataLine) continue
          const payload = dataLine.slice(5).trim()
          if (payload === '[DONE]') continue
          let ev: any
          try { ev = JSON.parse(payload) } catch { continue }

          if (ev.type === 'role_start') {
            patchMsg((cur) => ({ ...cur, speaker: ev.role_name || ev.role_id || 'Lead', model: ev.model, mode: ev.mode, skills: ev.skills || [], mentions: ev.mentions || [] }))
          } else if (ev.type === 'thinking_delta') {
            patchMsg((cur) => ({ ...cur, thinking: (cur.thinking || '') + (ev.delta || '') }))
          } else if (ev.type === 'text_delta') {
            patchMsg((cur) => ({ ...cur, text: cur.text + (ev.delta || '') }))
          } else if (ev.type === 'tool_call_start') {
            const card: ToolTraceCard = { call_id: ev.call_id, tool: ev.tool, summary: '正在执行…', status: 'running', args: ev.arguments, round: ev.round }
            patchMsg((cur) => ({ ...cur, traces: [...(cur.traces || []), card] }))
          } else if (ev.type === 'tool_call_result') {
            patchMsg((cur) => {
              const nextTraces = (cur.traces || []).map((t) =>
                t.call_id === ev.call_id ? { ...t, status: (ev.ok ? 'done' : 'error') as 'done' | 'error', ok: ev.ok, summary: ev.summary, duration_ms: ev.duration_ms } : t,
              )
              const nextPatches = ev.artifact?.kind === 'patch' && ev.artifact.data ? [...(cur.patches || []), ev.artifact.data] : (cur.patches || [])
              return {
                ...cur,
                traces: nextTraces,
                patches: nextPatches,
                capture: ev.artifact?.kind === 'capture' && ev.artifact.data ? ev.artifact.data : cur.capture,
                jumpTo: ev.artifact?.kind === 'jump_to' && ev.artifact.data ? ev.artifact.data : cur.jumpTo,
              }
            })
            if (ev.artifact) onArtifact(ev.artifact)
          } else if (ev.type === 'done') {
            patchMsg((cur) => ({
              ...cur,
              speaker: ev.role || cur.speaker,
              model: ev.model || cur.model,
              mode: ev.mode || cur.mode,
              text: cur.text || ev.reply || '已完成',
              capture: ev.capture || cur.capture,
              jumpTo: ev.jump_to || cur.jumpTo,
              patches: (ev.patches?.length ? ev.patches : cur.patches) || (ev.patch ? [ev.patch] : []),
            }))
            if (showBlackboard) loadBlackboard()
          }
        }
      }
    } catch (err: any) {
      patchMsg((cur) => ({ ...cur, speaker: '连接中断', text: cur.text || `流式连接失败: ${err?.message || err}` }))
    } finally {
      setBusy(false)
    }
  }

  const backendLabel = config?.secret_backend === 'wincred' ? 'Windows 凭据管理器' : config?.secret_backend === 'dpapi' ? 'Windows DPAPI 加密库' : '未配置 Key'
  const autoAllowed = serialStatus?.auto_experiment_allowed !== false
  const isEstop = Boolean(serialStatus?.emergency_stopped)
  const roles: SquadRole[] = config?.roles || []
  const activeRoleObj = roles.find((r) => r.id === selectedRole)

  return (
    <div className="h-full w-full flex flex-col bg-[#252526] border-l border-[#333337] text-xs overflow-hidden">
      <div className="px-2.5 py-1.5 border-b border-[#333337] flex items-center justify-between shrink-0">
        <div className="flex items-center gap-1.5 min-w-0">
          <Bot size={14} className="text-[#4fc1ff] shrink-0" />
          <div className="truncate"><span className="font-semibold text-[#e0e0e0]">AI 战队驾驶舱</span><span className="ml-1.5 text-[10px] text-[#888]">{activeRoleObj ? activeRoleObj.model : '自动路由'}</span></div>
        </div>
        <div className="flex items-center gap-0.5 shrink-0">
          <button onClick={() => setShowBlackboard((v) => !v)} className={`p-1 rounded hover:bg-[#333337] ${showBlackboard ? 'text-[#4fc1ff] bg-[#333337]' : 'text-[#aaa]'}`} title="共享黑板 (HardwareBlackboard)"><ClipboardList size={13} /></button>
          <button onClick={clearChat} className="p-1 rounded hover:bg-[#333337] text-[#aaa]" title="清空对话与上下文"><Trash2 size={13} /></button>
          <button onClick={() => onOpenSettings('ai_models')} className="p-1 rounded hover:bg-[#333337] text-[#aaa] hover:text-[#ffd23f]" title="打开统一设置中心的「AI 战队与多模型」页面 (Ctrl+,)"><Settings size={13} /></button>
        </div>
      </div>

      <div className="px-2.5 py-1 bg-[#1b1b1e] border-b border-[#333337] flex items-center justify-between gap-2 text-[10.5px] shrink-0">
        <label className="flex items-center gap-1.5 cursor-pointer select-none text-[#ccc]">
          <input type="checkbox" checked={autoAllowed} onChange={(e) => onToggleGuardrail(e.target.checked)} className="accent-[#007acc]" />
          <ShieldCheck size={11} className={autoAllowed ? 'text-emerald-400' : 'text-[#777]'} />
          <span>允许 AI 实验激励</span>
        </label>
        {isEstop && (
          <button onClick={onResetEstop} className="px-1.5 py-0.5 rounded bg-amber-600 hover:bg-amber-500 text-white text-[10px] font-medium flex items-center gap-1"><AlertTriangle size={10} /> 解除急停</button>
        )}
      </div>

      <div className="px-2 py-1.5 bg-[#1e1e1e] border-b border-[#333337] flex flex-wrap gap-1 shrink-0">
        <button onClick={() => setSelectedRole('auto')} className={`px-1.5 py-0.5 rounded text-[10px] border transition ${selectedRole === 'auto' ? 'bg-[#007acc]/35 border-[#007acc] text-white' : 'bg-[#2a2d2e] border-transparent text-[#bbb] hover:bg-[#34383a]'}`}>✨ 自动</button>
        {roles.map((r) => (
          <button key={r.id} onClick={() => setSelectedRole(r.id)} title={`${r.name} · ${r.model}\n${r.specialty || ''}`} className={`px-1.5 py-0.5 rounded text-[10px] flex items-center gap-1 border transition ${selectedRole === r.id ? 'bg-[#2f3b47] border-[#4fc1ff] text-white' : 'bg-[#2a2d2e] border-transparent text-[#ccc] hover:bg-[#34383a]'}`}>
            <span className="w-1.5 h-1.5 rounded-full" style={{ background: r.color || '#4fc1ff' }} />
            {r.name.split(' ')[0]}
          </button>
        ))}
      </div>

      <div className="px-2.5 py-1 bg-[#1b1d21] border-b border-[#333337] flex items-center justify-between gap-2 text-[10px] shrink-0">
        <span className="flex items-center gap-1 truncate text-[#a6aab4]">
          <Lock size={10} className={config?.api_key_configured ? 'text-emerald-400 shrink-0' : 'text-amber-300 shrink-0'} />
          <span className="truncate">{config?.api_key_configured ? `${backendLabel} · ${activeRoleObj?.model || config?.roles?.[0]?.model || '多模型在线'}` : '零 Key 本地闭环（未配外部密钥）'}</span>
        </span>
        <button onClick={() => onOpenSettings('ai_models')} className="text-[#4fc1ff] hover:underline shrink-0">设置</button>
      </div>

      {showBlackboard && <BlackboardDrawer blackboard={blackboard} onRefresh={loadBlackboard} />}

      <div className="px-2 py-1.5 border-b border-[#333337] grid grid-cols-2 gap-1 bg-[#202022] shrink-0">
        <button onClick={() => send('自动抓数测阶跃并整定 PID')} className="text-left px-1.5 py-1 rounded bg-[#2a2d2e] hover:bg-[#007acc]/30 text-[#ffd23f] flex items-center gap-1 text-[10.5px] truncate"><Sparkles size={10} className="shrink-0" /> PID 抓数整定</button>
        <button onClick={() => send('解码最新 HardFault 并定位源码')} className="text-left px-1.5 py-1 rounded bg-[#2a2d2e] hover:bg-rose-900/40 text-rose-300 text-[10.5px] truncate">🐞 HardFault 定位</button>
        <button onClick={() => send('审查 .ioc 与网表引脚冲突')} className="text-left px-1.5 py-1 rounded bg-[#2a2d2e] hover:bg-purple-900/40 text-purple-300 text-[10.5px] truncate">📐 .ioc 网表审查</button>
        <button onClick={() => send('运行 libngspice 仿真并计算 JLC04161H-7628 叠层阻抗')} className="text-left px-1.5 py-1 rounded bg-[#2a2d2e] hover:bg-emerald-900/40 text-emerald-300 text-[10.5px] truncate">⚡ SPICE+7628</button>
      </div>

      <div ref={scrollRef} className="flex-1 overflow-y-auto p-2.5 space-y-2.5">
        {messages.map((m) => (
          <ChatMessageCard
            key={m.id}
            msg={m}
            thinkingExpanded={Boolean(expandedThinking[m.id])}
            onToggleThinking={() => setExpandedThinking((p) => ({ ...p, [m.id]: !p[m.id] }))}
            onOpenPatch={onOpenPatch}
            onJumpTo={onJumpTo}
            onArtifact={onArtifact}
          />
        ))}
        {busy && <div className="text-[10.5px] text-[#888] px-1 flex items-center gap-1"><Loader2 size={11} className="animate-spin" /> 战队流式执行中…</div>}
      </div>

      <div className="p-2 border-t border-[#333337] bg-[#1e1e1e] space-y-1.5 shrink-0">
        <div className="flex flex-wrap gap-1">
          {activeFile && <button onClick={() => insertMention(`@${activeFile}`)} className="px-1.5 py-0.2 rounded bg-[#2a2d2e] hover:bg-[#3a3d40] text-[9.5px] text-[#4fc1ff]">@当前文件</button>}
          <button onClick={() => insertMention('@capture')} className="px-1.5 py-0.2 rounded bg-[#2a2d2e] hover:bg-[#3a3d40] text-[9.5px] text-[#ffd23f]">@capture</button>
          <button onClick={() => insertMention('@logs')} className="px-1.5 py-0.2 rounded bg-[#2a2d2e] hover:bg-[#3a3d40] text-[9.5px] text-rose-300">@logs</button>
          <button onClick={() => insertMention('@blackboard')} className="px-1.5 py-0.2 rounded bg-[#2a2d2e] hover:bg-[#3a3d40] text-[9.5px] text-emerald-300">@blackboard</button>
          {config?.api_key_configured && (
            <button onClick={() => send(input || '自动抓数测阶跃并整定 PID', true)} disabled={busy} className="ml-auto px-1.5 py-0.2 rounded bg-[#2a2d2e] hover:bg-[#3a3d40] text-[9.5px] text-[#ccc] flex items-center gap-0.5" title="强制使用零 Token 本地闭环速跑"><Zap size={9} /> 本地速跑</button>
          )}
        </div>
        <div className="flex gap-1.5">
          <input value={input} onChange={(e) => setInput(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && send(input)} placeholder="输入指令，支持 @User/main.c 或 @capture…" className="flex-1 px-2 py-1.5 rounded bg-[#252526] border border-[#3c3c3c] outline-none focus:border-[#007acc]" />
          <button onClick={() => send(input)} disabled={busy} className="px-2.5 rounded bg-[#007acc] hover:bg-[#1a8cd8] text-white disabled:opacity-50"><Send size={13} /></button>
        </div>
      </div>
    </div>
  )
}
