import React from 'react'
import { Activity, AlertCircle, Terminal, TerminalSquare } from 'lucide-react'
import { CaptureResult, SerialLog, SerialSample, WorkspaceData } from '../../types'
import { OscilloscopePane } from '../OscilloscopePane'
import { TerminalPane } from '../TerminalPane'

interface Props {
  height: number
  bottomTab: 'scope' | 'terminal' | 'serial' | 'problems'
  onTabChange: (t: 'scope' | 'terminal' | 'serial' | 'problems') => void
  samples: SerialSample[]
  serialStatus: any
  logs: SerialLog[]
  workspace: WorkspaceData | null
  lastCapture: CaptureResult | null
  capturing: boolean
  problemCount: number
  onCaptureAnalyze: (stimulusCmd?: string) => Promise<void>
  onSendCmd: (cmd: string) => Promise<void>
  onEstop: () => Promise<void>
  onRunBuild: () => void
  onOpenFile: (path: string, line?: number) => void
}

export const BottomPanelPane: React.FC<Props> = ({
  height, bottomTab, onTabChange, samples, serialStatus, logs, workspace,
  lastCapture, capturing, problemCount, onCaptureAnalyze, onSendCmd, onEstop,
  onRunBuild, onOpenFile,
}) => (
  <div style={{ height }} className="border-t border-[#333337] flex flex-col shrink-0 bg-[#181818]">
    <div className="h-7 px-2 bg-[#252526] border-b border-[#333337] flex items-center gap-4 text-[11px] shrink-0">
      <button onClick={() => onTabChange('scope')} className={`h-full flex items-center gap-1 border-b-2 ${bottomTab === 'scope' ? 'border-[#007acc] text-white' : 'border-transparent text-[#888]'}`}><Activity size={12} /> VOFA+ 实时示波器</button>
      <button onClick={() => onTabChange('terminal')} className={`h-full flex items-center gap-1 border-b-2 ${bottomTab === 'terminal' ? 'border-[#007acc] text-white' : 'border-transparent text-[#888]'}`}><TerminalSquare size={12} /> 终端 Terminal</button>
      <button onClick={() => onTabChange('serial')} className={`h-full flex items-center gap-1 border-b-2 ${bottomTab === 'serial' ? 'border-[#007acc] text-white' : 'border-transparent text-[#888]'}`}><Terminal size={12} /> 串口黑匣子 ({logs.length})</button>
      <button onClick={() => onTabChange('problems')} className={`h-full flex items-center gap-1 border-b-2 ${bottomTab === 'problems' ? 'border-[#007acc] text-white' : 'border-transparent text-[#888]'}`}><AlertCircle size={12} /> 问题与故障 ({problemCount})</button>
    </div>
    <div className="flex-1 min-h-0 overflow-hidden">
      {bottomTab === 'scope' && (
        <OscilloscopePane
          samples={samples}
          serialStatus={serialStatus}
          onCaptureAnalyze={onCaptureAnalyze}
          onSendCmd={onSendCmd}
          onEstop={onEstop}
          lastCapture={lastCapture}
          capturing={capturing}
        />
      )}
      {bottomTab === 'terminal' && <TerminalPane workspaceRoot={workspace?.root || ''} onRunBuild={onRunBuild} />}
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
            <div onClick={() => onOpenFile(workspace.hardfault_marker!.file, workspace.hardfault_marker!.line)} className="p-2 rounded bg-rose-950/50 border border-rose-700/50 cursor-pointer hover:bg-rose-900/40">
              <div className="text-rose-300 font-semibold">[HardFault] {workspace.hardfault_marker.file}:{workspace.hardfault_marker.line}</div>
              <div className="text-[#ddd] text-[11px]">{workspace.hardfault_marker.message}</div>
            </div>
          )}
          {(workspace?.diagnostics || []).map((d: any, i: number) => (
            <div key={i} onClick={() => d.file && onOpenFile(String(d.file).replace(/\\/g, '/'), Number(d.line) || 1)} className="p-1.5 rounded bg-[#23201b] border border-[#52462e] cursor-pointer hover:bg-[#2d2820]">
              <div className={d.severity === 'error' ? 'text-rose-300 font-medium' : 'text-amber-300 font-medium'}>[GCC {d.severity}] {d.file}:{d.line}:{d.col || 1}</div>
              <div className="text-[#ccc] text-[11px]">{d.message}</div>
            </div>
          ))}
          {!problemCount && <div className="text-[#777] p-2">当前无未处理的编译报错或崩溃定位标记。</div>}
        </div>
      )}
    </div>
  </div>
)
