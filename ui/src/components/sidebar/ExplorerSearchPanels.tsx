import React, { useState } from 'react'
import { ChevronDown, ChevronRight, FileCode, Folder, FolderOpen, Search } from 'lucide-react'
import { SymbolItem, TreeNode, WorkspaceData } from '../../types'

const FileTreeView: React.FC<{ nodes: TreeNode[]; depth?: number; onOpen: (p: string) => void }> = ({ nodes, depth = 0, onOpen }) => {
  const [openMap, setOpenMap] = useState<Record<string, boolean>>({})
  return (
    <div>
      {nodes.map((n) => {
        const isOpen = openMap[n.path] !== false
        if (n.type === 'dir') {
          return (
            <div key={n.path}>
              <div
                onClick={() => setOpenMap((m) => ({ ...m, [n.path]: !isOpen }))}
                style={{ paddingLeft: 8 + depth * 12 }}
                className="flex items-center gap-1 py-0.5 pr-2 cursor-pointer hover:bg-[#2a2d2e] text-[#cccccc]"
              >
                {isOpen ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
                {isOpen ? <FolderOpen size={13} className="text-[#dcb67a]" /> : <Folder size={13} className="text-[#dcb67a]" />}
                <span className="truncate">{n.name}</span>
              </div>
              {isOpen && n.children && <FileTreeView nodes={n.children} depth={depth + 1} onOpen={onOpen} />}
            </div>
          )
        }
        return (
          <div
            key={n.path}
            onClick={() => onOpen(n.path)}
            style={{ paddingLeft: 22 + depth * 12 }}
            className="flex items-center gap-1.5 py-0.5 pr-2 cursor-pointer hover:bg-[#2a2d2e] text-[#cccccc]"
          >
            <FileCode size={13} className={n.ext === '.c' || n.ext === '.h' ? 'text-[#519aba]' : n.ext === '.ioc' || n.ext === '.uvprojx' ? 'text-[#f0a500]' : 'text-[#9d9d9d]'} />
            <span className="truncate">{n.name}</span>
          </div>
        )
      })}
    </div>
  )
}

export const ExplorerPanel: React.FC<{
  workspace: WorkspaceData | null
  symbols: SymbolItem[]
  treeMode: 'keil' | 'physical'
  onTreeModeChange: (m: 'keil' | 'physical') => void
  onOpenFile: (path: string, line?: number) => void
  onJumpLine: (line: number) => void
}> = ({ workspace, symbols, treeMode, onTreeModeChange, onOpenFile, onJumpLine }) => (
  <>
    <div className="px-3 py-2 text-[11px] uppercase tracking-wider text-[#bbbbbb] font-semibold flex items-center justify-between border-b border-[#333337]">
      <span>工程资源管理器</span>
      <div className="flex rounded overflow-hidden border border-[#3c3c3c]">
        <button onClick={() => onTreeModeChange('keil')} className={`px-1.5 py-0.5 text-[10px] ${treeMode === 'keil' ? 'bg-[#007acc] text-white' : 'bg-[#1e1e1e] text-[#aaa]'}`}>
          Keil分组
        </button>
        <button onClick={() => onTreeModeChange('physical')} className={`px-1.5 py-0.5 text-[10px] ${treeMode === 'physical' ? 'bg-[#007acc] text-white' : 'bg-[#1e1e1e] text-[#aaa]'}`}>
          物理树
        </button>
      </div>
    </div>
    <div className="px-3 py-1.5 bg-[#1f1f22] text-[11px] text-[#dcb67a] border-b border-[#333337] truncate">
      🎯 {workspace?.target_name || '加载中…'} ({workspace?.mcu_name})
    </div>
    <div className="flex-1 overflow-y-auto py-1">
      {workspace && <FileTreeView nodes={treeMode === 'keil' ? workspace.keil_tree : workspace.physical_tree} onOpen={(p) => onOpenFile(p)} />}
    </div>
    <div className="border-t border-[#333337] max-h-[38%] flex flex-col">
      <div className="px-3 py-1 text-[10px] uppercase tracking-wider text-[#bbbbbb] bg-[#2a2d2e] font-semibold">
        C/C++ 符号大纲 (tree-sitter) · {symbols.length}
      </div>
      <div className="overflow-y-auto py-1">
        {symbols.length === 0 ? (
          <div className="px-3 py-1 text-[#777]">打开 .c/.h 文件查看函数与结构体</div>
        ) : (
          symbols.map((s, idx) => (
            <div key={`${s.name}-${idx}`} onClick={() => onJumpLine(s.line)} className="flex items-center justify-between px-3 py-0.5 cursor-pointer hover:bg-[#2a2d2e]">
              <span className="flex items-center gap-1.5 truncate">
                <span className={`text-[10px] font-bold ${s.kind === 'isr' ? 'text-rose-400' : s.kind === 'struct' ? 'text-amber-300' : 'text-sky-400'}`}>
                  {s.kind === 'isr' ? '⚡' : s.kind === 'struct' ? 'S' : s.kind === 'macro' ? 'M' : '𝑓'}
                </span>
                <span className="truncate">{s.name}</span>
              </span>
              <span className="text-[#777] text-[10px]">:{s.line}</span>
            </div>
          ))
        )}
      </div>
    </div>
  </>
)

export const SearchPanel: React.FC<{
  onSearch: (q: string) => Promise<any[]>
  onOpenFile: (path: string, line?: number) => void
}> = ({ onSearch, onOpenFile }) => {
  const [searchQ, setSearchQ] = useState('')
  const [searchHits, setSearchHits] = useState<any[]>([])

  return (
    <div className="p-2.5 flex flex-col h-full gap-2">
      <div className="text-[11px] font-semibold text-[#bbb] uppercase">全局代码搜索</div>
      <div className="flex gap-1">
        <input
          value={searchQ}
          onChange={(e) => setSearchQ(e.target.value)}
          onKeyDown={async (e) => e.key === 'Enter' && setSearchHits(await onSearch(searchQ))}
          placeholder="输入函数/寄存器名，如 PID_Init"
          className="flex-1 px-2 py-1 rounded bg-[#1e1e1e] border border-[#3c3c3c] outline-none focus:border-[#007acc]"
        />
        <button onClick={async () => setSearchHits(await onSearch(searchQ))} className="px-2 rounded bg-[#007acc] text-white">
          <Search size={13} />
        </button>
      </div>
      <div className="flex-1 overflow-y-auto space-y-1">
        {searchHits.map((h, i) => (
          <div key={i} onClick={() => onOpenFile(h.path, h.line)} className="p-1.5 rounded bg-[#1e1e1e] hover:bg-[#2f3236] cursor-pointer">
            <div className="text-[#4fc1ff] text-[11px] truncate">{h.path}:{h.line}</div>
            <div className="text-[#ccc] truncate font-mono text-[10px]">{h.preview}</div>
          </div>
        ))}
      </div>
    </div>
  )
}
