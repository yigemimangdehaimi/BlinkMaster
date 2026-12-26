import React, { useEffect, useMemo, useRef, useState } from 'react'
import { FileCode, Hash, TerminalSquare, Search, CornerDownLeft } from 'lucide-react'
import { SymbolItem } from '../types'

export interface QuickFileItem {
  path: string
  name: string
  ext?: string
  size?: number
}

export interface QuickCommandItem {
  id: string
  label: string
  detail?: string
  shortcut?: string
  action: () => void
}

interface Props {
  open: boolean
  initialPrefix: '' | '@' | '>'
  files: QuickFileItem[]
  symbols: SymbolItem[]
  commands: QuickCommandItem[]
  onClose: () => void
  onSelectFile: (path: string) => void
  onSelectSymbol: (line: number) => void
  onRunCommand: (cmd: QuickCommandItem) => void
}

export const QuickInputModal: React.FC<Props> = ({
  open,
  initialPrefix,
  files,
  symbols,
  commands,
  onClose,
  onSelectFile,
  onSelectSymbol,
  onRunCommand,
}) => {
  const [query, setQuery] = useState('')
  const [activeIdx, setActiveIdx] = useState(0)
  const inputRef = useRef<HTMLInputElement | null>(null)

  useEffect(() => {
    if (open) {
      setQuery(initialPrefix)
      setActiveIdx(0)
      setTimeout(() => inputRef.current?.focus(), 10)
    }
  }, [open, initialPrefix])

  const mode: 'file' | 'symbol' | 'command' = query.startsWith('>')
    ? 'command'
    : query.startsWith('@')
    ? 'symbol'
    : 'file'

  const needle = (mode === 'file' ? query : query.slice(1)).trim().toLowerCase()

  const items = useMemo(() => {
    if (mode === 'command') {
      return commands
        .filter((c) => !needle || `${c.label} ${c.detail || ''}`.toLowerCase().includes(needle))
        .slice(0, 40)
        .map((c) => ({ key: c.id, kind: 'command' as const, label: c.label, sub: c.detail || '', shortcut: c.shortcut, raw: c }))
    }
    if (mode === 'symbol') {
      return symbols
        .filter((s) => !needle || s.name.toLowerCase().includes(needle))
        .slice(0, 50)
        .map((s, i) => ({
          key: `${s.name}_${s.line}_${i}`,
          kind: 'symbol' as const,
          label: s.name,
          sub: `${s.kind} · 第 ${s.line} 行`,
          shortcut: undefined,
          raw: s,
        }))
    }
    return files
      .filter((f) => !needle || `${f.path} ${f.name}`.toLowerCase().includes(needle))
      .slice(0, 50)
      .map((f) => ({
        key: f.path,
        kind: 'file' as const,
        label: f.name,
        sub: f.path,
        shortcut: undefined,
        raw: f,
      }))
  }, [mode, needle, files, symbols, commands])

  useEffect(() => {
    setActiveIdx(0)
  }, [query])

  if (!open) return null

  const trigger = (idx: number) => {
    const it = items[idx]
    if (!it) return
    onClose()
    if (it.kind === 'file') onSelectFile(it.raw.path)
    else if (it.kind === 'symbol') onSelectSymbol(it.raw.line)
    else onRunCommand(it.raw)
  }

  return (
    <div className="fixed inset-0 z-50 bg-black/45 flex items-start justify-center pt-14" onClick={onClose}>
      <div
        className="w-[560px] max-w-[92vw] bg-[#252526] border border-[#454545] rounded-md shadow-2xl overflow-hidden text-xs"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-2 px-3 py-2 border-b border-[#3c3c3c] bg-[#1e1e1e]">
          {mode === 'command' ? (
            <TerminalSquare size={14} className="text-[#4fc1ff] shrink-0" />
          ) : mode === 'symbol' ? (
            <Hash size={14} className="text-amber-300 shrink-0" />
          ) : (
            <Search size={14} className="text-[#aaa] shrink-0" />
          )}
          <input
            ref={inputRef}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Escape') {
                onClose()
              } else if (e.key === 'ArrowDown') {
                e.preventDefault()
                setActiveIdx((i) => Math.min(Math.max(0, items.length - 1), i + 1))
              } else if (e.key === 'ArrowUp') {
                e.preventDefault()
                setActiveIdx((i) => Math.max(0, i - 1))
              } else if (e.key === 'Enter') {
                e.preventDefault()
                trigger(activeIdx)
              }
            }}
            placeholder="输入文件名跳转；输入 @ 跳符号；输入 > 执行命令…"
            className="flex-1 bg-transparent text-[#f0f0f0] outline-none text-[12.5px]"
          />
          <div className="flex gap-1 text-[10px] shrink-0">
            <button onClick={() => setQuery('')} className={`px-1.5 py-0.5 rounded ${mode === 'file' ? 'bg-[#007acc] text-white' : 'bg-[#2d2d2d] text-[#aaa]'}`}>文件</button>
            <button onClick={() => setQuery('@')} className={`px-1.5 py-0.5 rounded ${mode === 'symbol' ? 'bg-[#007acc] text-white' : 'bg-[#2d2d2d] text-[#aaa]'}`}>@符号</button>
            <button onClick={() => setQuery('>')} className={`px-1.5 py-0.5 rounded ${mode === 'command' ? 'bg-[#007acc] text-white' : 'bg-[#2d2d2d] text-[#aaa]'}`}>&gt;命令</button>
          </div>
        </div>
        <div className="max-h-72 overflow-y-auto py-1">
          {items.length === 0 ? (
            <div className="px-4 py-5 text-center text-[#888]">未找到匹配项</div>
          ) : (
            items.map((it, idx) => (
              <div
                key={it.key}
                onMouseEnter={() => setActiveIdx(idx)}
                onClick={() => trigger(idx)}
                className={`px-3 py-1.5 flex items-center justify-between gap-2 cursor-pointer ${
                  idx === activeIdx ? 'bg-[#04395e] text-white' : 'text-[#cccccc] hover:bg-[#2a2d2e]'
                }`}
              >
                <div className="flex items-center gap-2 min-w-0">
                  {it.kind === 'file' && <FileCode size={13} className="text-[#519aba] shrink-0" />}
                  {it.kind === 'symbol' && <Hash size={13} className="text-amber-300 shrink-0" />}
                  {it.kind === 'command' && <TerminalSquare size={13} className="text-[#4fc1ff] shrink-0" />}
                  <span className="truncate font-medium">{it.label}</span>
                  {it.sub && <span className="text-[10.5px] text-[#999] truncate">{it.sub}</span>}
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  {it.shortcut && <span className="text-[10px] px-1.5 py-0.5 rounded bg-[#1e1e1e] text-[#bbb] font-mono">{it.shortcut}</span>}
                  {idx === activeIdx && <CornerDownLeft size={11} className="text-[#aaa]" />}
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  )
}
