import React, { useEffect, useRef, useState } from 'react'
import { TerminalSquare, Play, Trash2, CheckCircle2, XCircle, Loader2 } from 'lucide-react'

interface TermEntry {
  id: number
  cmd: string
  cwd: string
  output: string
  ok: boolean
  returncode: number
  duration_ms: number
}

interface Props {
  workspaceRoot: string
  onRunBuild?: () => void
}

export const TerminalPane: React.FC<Props> = ({ workspaceRoot, onRunBuild }) => {
  const [cmd, setCmd] = useState('')
  const [busy, setBusy] = useState(false)
  const [history, setHistory] = useState<string[]>([])
  const [histIdx, setHistIdx] = useState(-1)
  const [entries, setEntries] = useState<TermEntry[]>([])
  const endRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [entries, busy])

  const exec = async (rawCmd: string) => {
    const clean = rawCmd.trim()
    if (!clean || busy) return
    setCmd('')
    setHistory((h) => [clean, ...h.filter((x) => x !== clean)].slice(0, 40))
    setHistIdx(-1)
    setBusy(true)
    try {
      const res = await fetch('/api/v1/ide/terminal/exec', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ cmd: clean }),
      }).then((r) => r.json())
      setEntries((prev) => [
        ...prev,
        {
          id: Date.now(),
          cmd: clean,
          cwd: res.cwd || workspaceRoot,
          output: res.output || '',
          ok: Boolean(res.ok),
          returncode: res.returncode ?? 0,
          duration_ms: res.duration_ms ?? 0,
        },
      ])
    } catch (err: any) {
      setEntries((prev) => [
        ...prev,
        {
          id: Date.now(),
          cmd: clean,
          cwd: workspaceRoot,
          output: `请求失败: ${err?.message || err}`,
          ok: false,
          returncode: -1,
          duration_ms: 0,
        },
      ])
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="h-full w-full flex flex-col bg-[#141416] text-[#d4d4d4] font-mono text-[11px]">
      <div className="px-2.5 py-1 bg-[#1e1e20] border-b border-[#333337] flex items-center justify-between gap-2 shrink-0 font-sans">
        <div className="flex items-center gap-1.5 text-[10.5px] text-[#bbb] truncate">
          <TerminalSquare size={12} className="text-[#4fc1ff] shrink-0" />
          <span className="truncate">PS {workspaceRoot}</span>
        </div>
        <div className="flex items-center gap-1 shrink-0 text-[10px]">
          {onRunBuild && (
            <button onClick={onRunBuild} className="px-1.5 py-0.5 rounded bg-[#007acc]/30 hover:bg-[#007acc]/55 text-[#9cdcfe]">
              编译检查
            </button>
          )}
          <button onClick={() => exec('Get-ChildItem -Name')} className="px-1.5 py-0.5 rounded bg-[#2a2d2e] hover:bg-[#3a3d40] text-[#ccc]">
            目录列表
          </button>
          <button onClick={() => exec('git status --short')} className="px-1.5 py-0.5 rounded bg-[#2a2d2e] hover:bg-[#3a3d40] text-[#ccc]">
            git status
          </button>
          <button onClick={() => setEntries([])} className="p-0.5 rounded hover:bg-[#3a3d40] text-[#aaa]" title="清空终端">
            <Trash2 size={12} />
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-2 space-y-2">
        {entries.length === 0 && (
          <div className="text-[#666] text-[10.5px]">集成 PowerShell 终端已就绪（关闭 stdin 防卡死，单命令限时 25s）。</div>
        )}
        {entries.map((en) => (
          <div key={en.id} className="space-y-0.5 border-b border-[#222226] pb-1.5">
            <div className="flex items-center justify-between gap-2">
              <div className="text-[#4fc1ff] truncate">
                <span className="text-[#6a9955]">PS&gt;</span> {en.cmd}
              </div>
              <div className="flex items-center gap-1.5 text-[9.5px] shrink-0">
                {en.ok ? <CheckCircle2 size={10} className="text-emerald-400" /> : <XCircle size={10} className="text-rose-400" />}
                <span className={en.ok ? 'text-emerald-400' : 'text-rose-400'}>exit {en.returncode}</span>
                <span className="text-[#777]">{en.duration_ms}ms</span>
              </div>
            </div>
            {en.output && (
              <pre className="whitespace-pre-wrap break-all text-[#cccccc] leading-snug pl-2">{en.output}</pre>
            )}
          </div>
        ))}
        {busy && (
          <div className="flex items-center gap-1.5 text-[#888]">
            <Loader2 size={11} className="animate-spin" /> 执行中…
          </div>
        )}
        <div ref={endRef} />
      </div>

      <div className="px-2 py-1.5 border-t border-[#333337] bg-[#1a1a1d] flex items-center gap-1.5 shrink-0">
        <span className="text-[#6a9955] font-bold">PS&gt;</span>
        <input
          value={cmd}
          onChange={(e) => setCmd(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              exec(cmd)
            } else if (e.key === 'ArrowUp' && history.length) {
              e.preventDefault()
              const next = Math.min(history.length - 1, histIdx + 1)
              setHistIdx(next)
              setCmd(history[next] || '')
            } else if (e.key === 'ArrowDown') {
              e.preventDefault()
              const next = Math.max(-1, histIdx - 1)
              setHistIdx(next)
              setCmd(next >= 0 ? history[next] : '')
            }
          }}
          placeholder="输入 PowerShell 命令后回车…"
          className="flex-1 bg-transparent outline-none text-[#f0f0f0]"
        />
        <button onClick={() => exec(cmd)} disabled={busy} className="px-2 py-0.5 rounded bg-[#007acc] hover:bg-[#1a8cd8] text-white disabled:opacity-50">
          <Play size={11} />
        </button>
      </div>
    </div>
  )
}
