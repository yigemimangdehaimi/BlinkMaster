import React from 'react'
import {
  CheckCircle2, ChevronDown, ChevronRight, FileDiff,
  Image as ImageIcon, Loader2, LocateFixed, XCircle,
} from 'lucide-react'
import { BlackboardState, CaptureResult, StagedPatch, ToolTraceCard } from '../../types'

export interface ChatMsg {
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

export const BlackboardDrawer: React.FC<{
  blackboard: BlackboardState | null
  onRefresh: () => void
}> = ({ blackboard, onRefresh }) => (
  <div className="p-2.5 bg-[#191d22] border-b border-[#3c3c3c] space-y-1.5 max-h-56 overflow-y-auto shrink-0 text-[10.5px]">
    <div className="flex items-center justify-between">
      <span className="font-semibold text-[#ffd23f]">共享硬件黑板 (HardwareBlackboard)</span>
      <button onClick={onRefresh} className="text-[#4fc1ff] hover:underline text-[10px]">刷新</button>
    </div>
    {blackboard ? (
      <>
        <div className="grid grid-cols-2 gap-1 text-[10px] text-[#ccc]">
          <div className="p-1 rounded bg-[#141416]">MCU: {blackboard.ide?.mcu_name}</div>
          <div className="p-1 rounded bg-[#141416]">串口: {blackboard.serial?.port}</div>
          <div className="p-1 rounded bg-[#141416]">超调: {blackboard.last_capture?.overshoot_pct ?? '—'}%</div>
          <div className="p-1 rounded bg-[#141416]">待审补丁: {blackboard.ide?.pending_patches?.length ?? 0}</div>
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
)

export const ChatMessageCard: React.FC<{
  msg: ChatMsg
  thinkingExpanded: boolean
  onToggleThinking: () => void
  onOpenPatch: (p: StagedPatch) => void
  onJumpTo: (loc: { file: string; line: number; message?: string }) => void
  onArtifact: (artifact: { kind: string; data: any }) => void
}> = ({ msg: m, thinkingExpanded, onToggleThinking, onOpenPatch, onJumpTo, onArtifact }) => (
  <div className={`rounded p-2 leading-relaxed whitespace-pre-wrap break-words ${m.role === 'user' ? 'bg-[#007acc]/25 border border-[#007acc]/40 ml-4' : 'bg-[#1e1e1e] border border-[#333337]'}`}>
    {m.speaker && (
      <div className="flex items-center justify-between gap-1 mb-1">
        <span className="text-[10px] font-semibold text-[#4fc1ff] truncate">{m.speaker}</span>
        {m.model && <span className="text-[9px] px-1 rounded bg-[#2a2d2e] text-[#999] font-mono shrink-0">{m.model}</span>}
      </div>
    )}
    {m.skills && m.skills.length > 0 && (
      <div className="flex flex-wrap gap-1 mb-1">
        {m.skills.map((sk) => <span key={sk} className="text-[9px] px-1 py-0.2 rounded bg-purple-900/40 text-purple-200">SKILL: {sk}</span>)}
      </div>
    )}
    {m.thinking && (
      <div className="mb-1.5 rounded bg-[#16181c] border border-[#2d3138]">
        <button onClick={onToggleThinking} className="w-full px-1.5 py-0.5 flex items-center gap-1 text-[9.5px] text-[#9aa5b1] hover:text-white">
          {thinkingExpanded ? <ChevronDown size={10} /> : <ChevronRight size={10} />}
          思考过程 ({m.thinking.length} 字)
        </button>
        {thinkingExpanded && <div className="px-2 pb-1.5 text-[10px] text-[#8b949e] font-mono">{m.thinking}</div>}
      </div>
    )}
    {m.traces && m.traces.length > 0 && (
      <div className="mb-1.5 space-y-1">
        {m.traces.map((tr, k) => (
          <div key={tr.call_id || k} className="text-[10px] px-1.5 py-1 rounded bg-[#252526] border border-[#34343a] font-mono">
            <div className="flex items-center justify-between gap-1">
              <span className="flex items-center gap-1 truncate text-[#ffd23f]">
                {tr.status === 'running' ? <Loader2 size={10} className="animate-spin text-[#4fc1ff] shrink-0" /> : tr.ok === false || tr.status === 'error' ? <XCircle size={10} className="text-rose-400 shrink-0" /> : <CheckCircle2 size={10} className="text-emerald-400 shrink-0" />}
                <span className="truncate">{tr.tool}</span>
              </span>
              {tr.duration_ms !== undefined && <span className="text-[9px] text-[#777] shrink-0">{tr.duration_ms}ms</span>}
            </div>
            <div className="text-[9.5px] text-[#b5cea8] mt-0.5 truncate">{tr.summary}</div>
          </div>
        ))}
      </div>
    )}
    {m.text && <div className="text-[11.5px]">{m.text}</div>}
    {m.patches?.map((p) => (
      <button key={p.patch_id} onClick={() => onOpenPatch(p)} className="mt-1.5 w-full py-1 rounded bg-amber-600/30 hover:bg-amber-600/50 border border-amber-500/50 text-amber-200 flex items-center justify-center gap-1 font-medium text-[11px]">
        <FileDiff size={12} /> 审批补丁：{p.rel_path} ({p.patch_id})
      </button>
    ))}
    {m.jumpTo && (
      <button onClick={() => onJumpTo({ file: m.jumpTo!.file, line: m.jumpTo!.line, message: 'HardFault' })} className="mt-1.5 w-full py-1 rounded bg-rose-700/35 hover:bg-rose-700/55 border border-rose-500/50 text-rose-200 flex items-center justify-center gap-1 text-[11px]">
        <LocateFixed size={12} /> 跳转故障行：{m.jumpTo.file}:{m.jumpTo.line}
      </button>
    )}
    {m.capture?.plot_url && (
      <button onClick={() => onArtifact({ kind: 'capture', data: m.capture })} className="mt-1.5 w-full py-1 rounded bg-[#007acc]/25 hover:bg-[#007acc]/40 border border-[#007acc]/50 text-[#4fc1ff] flex items-center justify-center gap-1 text-[11px]">
        <ImageIcon size={12} /> 同步至示波器 KPI ({m.capture.samples} 点)
      </button>
    )}
  </div>
)
