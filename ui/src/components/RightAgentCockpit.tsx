import React, { useEffect, useRef, useState } from 'react'
import {
  Bot, Settings, Send, Sparkles, FileDiff, ClipboardList, Trash2,
  ShieldCheck, AlertTriangle, ChevronDown, ChevronRight, Lock, CheckCircle2,
  XCircle, Loader2, LocateFixed, Image as ImageIcon, Zap,
} from 'lucide-react'
import { BlackboardState, CaptureResult, SquadRole, StagedPatch, ToolTraceCard } from '../types'

interface Msg {
  id: string
  role: 'user' | 'assistant'
  speaker?: string
  model?: string
  mode?: string
  skills?: string[]
  mentions?: string[]
  thinking?: string
  text: string
  traces?: ToolTraceCard[]
  patches?: StagedPatch[]
  capture?: CaptureResult | null
  jumpTo?: { file: string; line: number; function?: string } | null
}

interface Props {
  config: any
  activeFile?: string | null
  activeCode?: string | null
  serialStatus: any
  onSaveConfig: (cfg: any) => Promise<void>
  onOpenPatch: (patch: StagedPatch) => void
  onToggleGuardrail: (allowed: boolean) => Promise<void>
  onResetEstop: () => Promise<void>
  onJumpTo: (loc: { file: string; line: number; message?: string }) => void
  onArtifact: (artifact: { kind: string; data: any }) => void
}

const INITIAL_MSG: Msg = {
  id: 'welcome',
  role: 'assistant',
  speaker: '总工 Lead',
  text: '欢迎使用 **点灯大师 (BlinkMaster) M2**！五角色多轮 Tool-Calling 战队已就绪。\n\n支持 **流式思考 / 工具调用卡片 / `@` 上下文引用 / Windows 原生加密凭据 / 共享黑板**。\n无需先配 API Key，点击快捷指令即可体验零 Key 闭环。',
}

export const RightAgentCockpit: React.FC<Props> = ({
  config,
  activeFile,
  activeCode,
  serialStatus,
  onSaveConfig,
  onOpenPatch,
  onToggleGuardrail,
  onResetEstop,
  onJumpTo,
  onArtifact,
}) => {
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [selectedRole, setSelectedRole] = useState<string>('auto')
  const [showCfg, setShowCfg] = useState(false)
  const [showBlackboard, setShowBlackboard] = useState(false)
  const [blackboard, setBlackboard] = useState<BlackboardState | null>(null)
  const [baseUrl, setBaseUrl] = useState(config?.base_url || 'https://rivernexus.vip/v1')
  const [apiKey, setApiKey] = useState('')
  const [roleDrafts, setRoleDrafts] = useState<SquadRole[]>([])
  const [expandedThinking, setExpandedThinking] = useState<Record<string, boolean>>({})
  const [messages, setMessages] = useState<Msg[]>([INITIAL_MSG])
  const scrollRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    if (!config) return
    if (config.base_url) setBaseUrl(config.base_url)
    if (Array.isArray(config.roles)) {
      setRoleDrafts(config.roles.map((r: SquadRole) => ({ ...r })))
    }
  }, [config])

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight
    }
  }, [messages, busy])

  const loadBlackboard = async () => {
    try {
      const bb = await fetch('/api/v1/squad/blackboard').then((r) => r.json())
      setBlackboard(bb)
    } catch {}
  }

  useEffect(() => {
    if (showBlackboard) {
      loadBlackboard()
    }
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

    const userMsg: Msg = { id: `u_${Date.now()}`, role: 'user', text: clean }
    const asstId = `a_${Date.now()}`
    const placeholder: Msg = {
      id: asstId,
      role: 'assistant',
      speaker: '调度中…',
      text: '',
      thinking: '',
      traces: [],
      patches: [],
      capture: null,
      jumpTo: null,
    }
    setMessages((m) => [...m, userMsg, placeholder])
    setBusy(true)

    const patchMsg = (updater: (cur: Msg) => Msg) => {
      setMessages((prev) => prev.map((msg) => (msg.id === asstId ? updater(msg) : msg)))
    }

    try {
      const resp = await fetch('/api/v1/squad/chat/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          prompt: clean,
          context: {
            role_id: selectedRole === 'auto' ? undefined : selectedRole,
            force_autopilot: forceAutopilot,
            active_file: activeFile || undefined,
            active_code: activeCode || undefined,
          },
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
          const dataLine = frame
            .split('\n')
            .map((l) => l.trim())
            .find((l) => l.startsWith('data:'))
          if (!dataLine) continue
          const payload = dataLine.slice(5).trim()
          if (payload === '[DONE]') continue
          let ev: any
          try {
            ev = JSON.parse(payload)
          } catch {
            continue
          }

          if (ev.type === 'role_start') {
            patchMsg((cur) => ({
              ...cur,
              speaker: ev.role_name || ev.role_id || 'Lead',
              model: ev.model,
              mode: ev.mode,
              skills: ev.skills || [],
              mentions: ev.mentions || [],
            }))
          } else if (ev.type === 'thinking_delta') {
            patchMsg((cur) => ({ ...cur, thinking: (cur.thinking || '') + (ev.delta || '') }))
          } else if (ev.type === 'text_delta') {
            patchMsg((cur) => ({ ...cur, text: cur.text + (ev.delta || '') }))
          } else if (ev.type === 'tool_call_start') {
            const card: ToolTraceCard = {
              call_id: ev.call_id,
              tool: ev.tool,
              summary: '正在执行…',
              status: 'running',
              args: ev.arguments,
              round: ev.round,
            }
            patchMsg((cur) => ({ ...cur, traces: [...(cur.traces || []), card] }))
          } else if (ev.type === 'tool_call_result') {
            patchMsg((cur) => {
              const nextTraces = (cur.traces || []).map((t) =>
                t.call_id === ev.call_id
                  ? { ...t, status: (ev.ok ? 'done' : 'error') as 'done' | 'error', ok: ev.ok, summary: ev.summary, duration_ms: ev.duration_ms }
                  : t,
              )
              const nextPatches = [...(cur.patches || [])]
              let nextCap = cur.capture
              let nextJump = cur.jumpTo
              if (ev.artifact?.kind === 'patch' && ev.artifact.data) {
                nextPatches.push(ev.artifact.data)
              } else if (ev.artifact?.kind === 'capture' && ev.artifact.data) {
                nextCap = ev.artifact.data
              } else if (ev.artifact?.kind === 'jump_to' && ev.artifact.data) {
                nextJump = ev.artifact.data
              }
              return { ...cur, traces: nextTraces, patches: nextPatches, capture: nextCap, jumpTo: nextJump }
            })
            if (ev.artifact) {
              onArtifact(ev.artifact)
            }
          } else if (ev.type === 'done') {
            patchMsg((cur) => ({
              ...cur,
              speaker: ev.role || cur.speaker,
              model: ev.model || cur.model,
              mode: ev.mode || cur.mode,
              text: cur.text || ev.reply || '已完成',
              capture: ev.capture || cur.capture,
              jumpTo: ev.jump_to || cur.jumpTo,
              patches: (ev.patches && ev.patches.length ? ev.patches : cur.patches) || (ev.patch ? [ev.patch] : []),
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

  const backendLabel =
    config?.secret_backend === 'wincred'
      ? 'Windows 凭据管理器'
      : config?.secret_backend === 'dpapi'
      ? 'Windows DPAPI 加密库'
      : '未配置 Key'

  const autoAllowed = serialStatus?.auto_experiment_allowed !== false
  const isEstop = Boolean(serialStatus?.emergency_stopped)
  const roles: SquadRole[] = config?.roles || []
  const activeRoleObj = roles.find((r) => r.id === selectedRole)

  return (
    <div className="h-full w-full flex flex-col bg-[#252526] border-l border-[#333337] text-xs overflow-hidden">
      {/* Header */}
      <div className="px-2.5 py-1.5 border-b border-[#333337] flex items-center justify-between shrink-0">
        <div className="flex items-center gap-1.5 min-w-0">
          <Bot size={14} className="text-[#4fc1ff] shrink-0" />
          <div className="truncate">
            <span className="font-semibold text-[#e0e0e0]">AI 战队驾驶舱</span>
            <span className="ml-1.5 text-[10px] text-[#888]">
              {activeRoleObj ? activeRoleObj.model : '自动路由'}
            </span>
          </div>
        </div>
        <div className="flex items-center gap-0.5 shrink-0">
          <button
            onClick={() => setShowBlackboard((v) => !v)}
            className={`p-1 rounded hover:bg-[#333337] ${showBlackboard ? 'text-[#4fc1ff] bg-[#333337]' : 'text-[#aaa]'}`}
            title="共享黑板 (HardwareBlackboard)"
          >
            <ClipboardList size={13} />
          </button>
          <button onClick={clearChat} className="p-1 rounded hover:bg-[#333337] text-[#aaa]" title="清空对话与上下文">
            <Trash2 size={13} />
          </button>
          <button
            onClick={() => setShowCfg((v) => !v)}
            className={`p-1 rounded hover:bg-[#333337] ${showCfg ? 'text-[#ffd23f] bg-[#333337]' : 'text-[#aaa]'}`}
            title="多模型中转站与角色模型配置"
          >
            <Settings size={13} />
          </button>
        </div>
      </div>

      {/* Safety Guardrail Bar */}
      <div className="px-2.5 py-1 bg-[#1b1b1e] border-b border-[#333337] flex items-center justify-between gap-2 text-[10.5px] shrink-0">
        <label className="flex items-center gap-1.5 cursor-pointer select-none text-[#ccc]">
          <input
            type="checkbox"
            checked={autoAllowed}
            onChange={(e) => onToggleGuardrail(e.target.checked)}
            className="accent-[#007acc]"
          />
          <ShieldCheck size={11} className={autoAllowed ? 'text-emerald-400' : 'text-[#777]'} />
          <span>允许 AI 实验激励</span>
        </label>
        {isEstop && (
          <button
            onClick={onResetEstop}
            className="px-1.5 py-0.5 rounded bg-amber-600 hover:bg-amber-500 text-white text-[10px] font-medium flex items-center gap-1"
          >
            <AlertTriangle size={10} /> 解除急停
          </button>
        )}
      </div>

      {/* Interactive 5-Role Selector Pills */}
      <div className="px-2 py-1.5 bg-[#1e1e1e] border-b border-[#333337] flex flex-wrap gap-1 shrink-0">
        <button
          onClick={() => setSelectedRole('auto')}
          className={`px-1.5 py-0.5 rounded text-[10px] border transition ${
            selectedRole === 'auto'
              ? 'bg-[#007acc]/35 border-[#007acc] text-white'
              : 'bg-[#2a2d2e] border-transparent text-[#bbb] hover:bg-[#34383a]'
          }`}
        >
          ✨ 自动
        </button>
        {roles.map((r) => (
          <button
            key={r.id}
            onClick={() => setSelectedRole(r.id)}
            title={`${r.name} · ${r.model}\n${r.specialty || ''}`}
            className={`px-1.5 py-0.5 rounded text-[10px] flex items-center gap-1 border transition ${
              selectedRole === r.id
                ? 'bg-[#2f3b47] border-[#4fc1ff] text-white'
                : 'bg-[#2a2d2e] border-transparent text-[#ccc] hover:bg-[#34383a]'
            }`}
          >
            <span className="w-1.5 h-1.5 rounded-full" style={{ background: r.color || '#4fc1ff' }} />
            {r.name.split(' ')[0]}
          </button>
        ))}
      </div>

      {/* Multi-Model & Encrypted Secret Config Drawer */}
      {showCfg && (
        <div className="p-2.5 bg-[#1d2024] border-b border-[#3c3c3c] space-y-2 max-h-72 overflow-y-auto shrink-0">
          <div className="flex items-center justify-between">
            <span className="text-[10.5px] font-semibold text-[#4fc1ff]">多模型中转站 & 角色模型配置</span>
            <span className="flex items-center gap-1 text-[9.5px] px-1.5 py-0.5 rounded bg-[#252526] text-emerald-300">
              <Lock size={9} /> {backendLabel}
            </span>
          </div>
          <input
            value={baseUrl}
            onChange={(e) => setBaseUrl(e.target.value)}
            placeholder="https://rivernexus.vip/v1"
            className="w-full px-2 py-1 rounded bg-[#141416] border border-[#3c3c3c] outline-none text-[11px]"
          />
          <div className="flex gap-1">
            <input
              type="password"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder={config?.api_key_configured ? `已加密保存 (${config.api_key_masked})` : '输入 API Key (加密存本机)'}
              className="flex-1 px-2 py-1 rounded bg-[#141416] border border-[#3c3c3c] outline-none text-[11px]"
            />
            {config?.api_key_configured && (
              <button
                onClick={async () => {
                  await onSaveConfig({ clear_api_key: true })
                  setApiKey('')
                }}
                className="px-2 rounded bg-rose-800/80 hover:bg-rose-700 text-white text-[10px]"
              >
                清除
              </button>
            )}
          </div>
          <div className="space-y-1 pt-0.5">
            <div className="flex items-center justify-between text-[10px] text-[#aaa]">
              <span>五角色独立模型 ID</span>
              <button
                onClick={async () => {
                  await onSaveConfig({ reset_roles: true })
                }}
                className="text-[#4fc1ff] hover:underline"
              >
                恢复默认
              </button>
            </div>
            {roleDrafts.map((rd, idx) => (
              <div key={rd.id} className="flex items-center gap-1.5">
                <span className="w-12 text-[10px] flex items-center gap-1 shrink-0 truncate text-[#ccc]">
                  <span className="w-1.5 h-1.5 rounded-full shrink-0" style={{ background: rd.color }} />
                  {rd.name.split(' ')[0]}
                </span>
                <input
                  value={rd.model}
                  onChange={(e) => {
                    const val = e.target.value
                    setRoleDrafts((prev) => prev.map((it, i) => (i === idx ? { ...it, model: val } : it)))
                  }}
                  className="flex-1 px-1.5 py-0.5 rounded bg-[#141416] border border-[#333337] font-mono text-[10px] outline-none focus:border-[#007acc]"
                />
              </div>
            ))}
          </div>
          <button
            onClick={async () => {
              await onSaveConfig({ base_url: baseUrl, api_key: apiKey, roles: roleDrafts })
              setApiKey('')
              setShowCfg(false)
            }}
            className="w-full py-1 rounded bg-[#007acc] hover:bg-[#1a8cd8] text-white font-medium"
          >
            保存全部配置
          </button>
        </div>
      )}

      {/* Shared HardwareBlackboard Drawer */}
      {showBlackboard && (
        <div className="p-2.5 bg-[#191d22] border-b border-[#3c3c3c] space-y-1.5 max-h-56 overflow-y-auto shrink-0 text-[10.5px]">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-[#ffd23f]">共享硬件黑板 (HardwareBlackboard)</span>
            <button onClick={loadBlackboard} className="text-[#4fc1ff] hover:underline text-[10px]">刷新</button>
          </div>
          {blackboard ? (
            <>
              <div className="grid grid-cols-2 gap-1 text-[10px] text-[#ccc]">
                <div className="p-1 rounded bg-[#141416]">MCU: {blackboard.ide?.mcu_name}</div>
                <div className="p-1 rounded bg-[#141416]">串口: {blackboard.serial?.port}</div>
                <div className="p-1 rounded bg-[#141416]">
                  超调: {blackboard.last_capture?.overshoot_pct ?? '—'}%
                </div>
                <div className="p-1 rounded bg-[#141416]">
                  待审补丁: {blackboard.ide?.pending_patches?.length ?? 0}
                </div>
              </div>
              <div className="text-[10px] text-[#999] pt-0.5">最近工具调用 ({blackboard.recent_tool_calls.length})</div>
              <div className="space-y-0.5">
                {blackboard.recent_tool_calls.slice(-6).reverse().map((c, idx) => (
                  <div key={idx} className="px-1.5 py-0.5 rounded bg-[#141416] flex items-center justify-between gap-1 font-mono text-[9.5px]">
                    <span className={c.ok ? 'text-emerald-300 truncate' : 'text-rose-400 truncate'}>{c.tool}</span>
                    <span className="text-[#777] shrink-0">{c.duration_ms}ms</span>
                  </div>
                ))}
              </div>
            </>
          ) : (
            <div className="text-[#777]">加载黑板状态中…</div>
          )}
        </div>
      )}

      {/* Quick Autopilot Chips */}
      <div className="px-2 py-1.5 border-b border-[#333337] grid grid-cols-2 gap-1 bg-[#202022] shrink-0">
        <button onClick={() => send('自动抓数测阶跃并整定 PID')} className="text-left px-1.5 py-1 rounded bg-[#2a2d2e] hover:bg-[#007acc]/30 text-[#ffd23f] flex items-center gap-1 text-[10.5px] truncate">
          <Sparkles size={10} className="shrink-0" /> PID 抓数整定
        </button>
        <button onClick={() => send('解码最新 HardFault 并定位源码')} className="text-left px-1.5 py-1 rounded bg-[#2a2d2e] hover:bg-rose-900/40 text-rose-300 text-[10.5px] truncate">
          🐞 HardFault 定位
        </button>
        <button onClick={() => send('审查 .ioc 与网表引脚冲突')} className="text-left px-1.5 py-1 rounded bg-[#2a2d2e] hover:bg-purple-900/40 text-purple-300 text-[10.5px] truncate">
          📐 .ioc 网表审查
        </button>
        <button onClick={() => send('运行 libngspice 仿真并计算 JLC04161H-7628 叠层阻抗')} className="text-left px-1.5 py-1 rounded bg-[#2a2d2e] hover:bg-emerald-900/40 text-emerald-300 text-[10.5px] truncate">
          ⚡ SPICE+7628
        </button>
      </div>

      {/* Streaming Chat Messages */}
      <div ref={scrollRef} className="flex-1 overflow-y-auto p-2.5 space-y-2.5">
        {messages.map((m) => (
          <div
            key={m.id}
            className={`rounded p-2 leading-relaxed whitespace-pre-wrap break-words ${
              m.role === 'user'
                ? 'bg-[#007acc]/25 border border-[#007acc]/40 ml-4'
                : 'bg-[#1e1e1e] border border-[#333337]'
            }`}
          >
            {m.speaker && (
              <div className="flex items-center justify-between gap-1 mb-1">
                <span className="text-[10px] font-semibold text-[#4fc1ff] truncate">{m.speaker}</span>
                {m.model && (
                  <span className="text-[9px] px-1 rounded bg-[#2a2d2e] text-[#999] font-mono shrink-0">
                    {m.model}
                  </span>
                )}
              </div>
            )}

            {m.skills && m.skills.length > 0 && (
              <div className="flex flex-wrap gap-1 mb-1">
                {m.skills.map((sk) => (
                  <span key={sk} className="text-[9px] px-1 py-0.2 rounded bg-purple-900/40 text-purple-200">
                    SKILL: {sk}
                  </span>
                ))}
              </div>
            )}

            {m.thinking && (
              <div className="mb-1.5 rounded bg-[#16181c] border border-[#2d3138]">
                <button
                  onClick={() => setExpandedThinking((p) => ({ ...p, [m.id]: !p[m.id] }))}
                  className="w-full px-1.5 py-0.5 flex items-center gap-1 text-[9.5px] text-[#9aa5b1] hover:text-white"
                >
                  {expandedThinking[m.id] ? <ChevronDown size={10} /> : <ChevronRight size={10} />}
                  思考过程 ({m.thinking.length} 字)
                </button>
                {expandedThinking[m.id] && (
                  <div className="px-2 pb-1.5 text-[10px] text-[#8b949e] font-mono">{m.thinking}</div>
                )}
              </div>
            )}

            {m.traces && m.traces.length > 0 && (
              <div className="mb-1.5 space-y-1">
                {m.traces.map((tr, k) => (
                  <div
                    key={tr.call_id || k}
                    className="text-[10px] px-1.5 py-1 rounded bg-[#252526] border border-[#34343a] font-mono"
                  >
                    <div className="flex items-center justify-between gap-1">
                      <span className="flex items-center gap-1 truncate text-[#ffd23f]">
                        {tr.status === 'running' ? (
                          <Loader2 size={10} className="animate-spin text-[#4fc1ff] shrink-0" />
                        ) : tr.ok === false || tr.status === 'error' ? (
                          <XCircle size={10} className="text-rose-400 shrink-0" />
                        ) : (
                          <CheckCircle2 size={10} className="text-emerald-400 shrink-0" />
                        )}
                        <span className="truncate">{tr.tool}</span>
                      </span>
                      {tr.duration_ms !== undefined && (
                        <span className="text-[9px] text-[#777] shrink-0">{tr.duration_ms}ms</span>
                      )}
                    </div>
                    <div className="text-[9.5px] text-[#b5cea8] mt-0.5 truncate">{tr.summary}</div>
                  </div>
                ))}
              </div>
            )}

            {m.text && <div className="text-[11.5px]">{m.text}</div>}

            {m.patches &&
              m.patches.map((p) => (
                <button
                  key={p.patch_id}
                  onClick={() => onOpenPatch(p)}
                  className="mt-1.5 w-full py-1 rounded bg-amber-600/30 hover:bg-amber-600/50 border border-amber-500/50 text-amber-200 flex items-center justify-center gap-1 font-medium text-[11px]"
                >
                  <FileDiff size={12} /> 审批补丁：{p.rel_path} ({p.patch_id})
                </button>
              ))}

            {m.jumpTo && (
              <button
                onClick={() => onJumpTo({ file: m.jumpTo!.file, line: m.jumpTo!.line, message: 'HardFault' })}
                className="mt-1.5 w-full py-1 rounded bg-rose-700/35 hover:bg-rose-700/55 border border-rose-500/50 text-rose-200 flex items-center justify-center gap-1 text-[11px]"
              >
                <LocateFixed size={12} /> 跳转故障行：{m.jumpTo.file}:{m.jumpTo.line}
              </button>
            )}

            {m.capture?.plot_url && (
              <button
                onClick={() => onArtifact({ kind: 'capture', data: m.capture })}
                className="mt-1.5 w-full py-1 rounded bg-[#007acc]/25 hover:bg-[#007acc]/40 border border-[#007acc]/50 text-[#4fc1ff] flex items-center justify-center gap-1 text-[11px]"
              >
                <ImageIcon size={12} /> 同步至示波器 KPI ({m.capture.samples} 点)
              </button>
            )}
          </div>
        ))}
        {busy && <div className="text-[10.5px] text-[#888] px-1 flex items-center gap-1"><Loader2 size={11} className="animate-spin" /> 战队流式执行中…</div>}
      </div>

      {/* @ Context Mention Chips + Input */}
      <div className="p-2 border-t border-[#333337] bg-[#1e1e1e] space-y-1.5 shrink-0">
        <div className="flex flex-wrap gap-1">
          {activeFile && (
            <button onClick={() => insertMention(`@${activeFile}`)} className="px-1.5 py-0.2 rounded bg-[#2a2d2e] hover:bg-[#3a3d40] text-[9.5px] text-[#4fc1ff]">
              @当前文件
            </button>
          )}
          <button onClick={() => insertMention('@capture')} className="px-1.5 py-0.2 rounded bg-[#2a2d2e] hover:bg-[#3a3d40] text-[9.5px] text-[#ffd23f]">
            @capture
          </button>
          <button onClick={() => insertMention('@logs')} className="px-1.5 py-0.2 rounded bg-[#2a2d2e] hover:bg-[#3a3d40] text-[9.5px] text-rose-300">
            @logs
          </button>
          <button onClick={() => insertMention('@blackboard')} className="px-1.5 py-0.2 rounded bg-[#2a2d2e] hover:bg-[#3a3d40] text-[9.5px] text-emerald-300">
            @blackboard
          </button>
          {config?.api_key_configured && (
            <button
              onClick={() => send(input || '自动抓数测阶跃并整定 PID', true)}
              disabled={busy}
              className="ml-auto px-1.5 py-0.2 rounded bg-[#2a2d2e] hover:bg-[#3a3d40] text-[9.5px] text-[#ccc] flex items-center gap-0.5"
              title="强制使用零 Token 本地闭环速跑"
            >
              <Zap size={9} /> 本地速跑
            </button>
          )}
        </div>
        <div className="flex gap-1.5">
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && send(input)}
            placeholder="输入指令，支持 @User/main.c 或 @capture…"
            className="flex-1 px-2 py-1.5 rounded bg-[#252526] border border-[#3c3c3c] outline-none focus:border-[#007acc]"
          />
          <button onClick={() => send(input)} disabled={busy} className="px-2.5 rounded bg-[#007acc] hover:bg-[#1a8cd8] text-white disabled:opacity-50">
            <Send size={13} />
          </button>
        </div>
      </div>
    </div>
  )
}
