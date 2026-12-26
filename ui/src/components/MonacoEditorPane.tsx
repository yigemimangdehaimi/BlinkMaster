import React, { useEffect, useRef } from 'react'
import * as monaco from 'monaco-editor'
import editorWorker from 'monaco-editor/esm/vs/editor/editor.worker?worker'
import jsonWorker from 'monaco-editor/esm/vs/language/json/json.worker?worker'
import { Check, X, Save, FileCode2, RotateCcw } from 'lucide-react'
import { OpenTab, StagedPatch } from '../types'

// 100% OFFLINE local Monaco Worker binding (zero CDN fetches!)
;(self as any).MonacoEnvironment = {
  getWorker(_moduleId: string, label: string) {
    if (label === 'json') return new jsonWorker()
    return new editorWorker()
  },
}

interface Props {
  tab: OpenTab | null
  activePatch: StagedPatch | null
  jumpLine: { line: number; nonce: number } | null
  hardfaultLine: number | null
  diagnostics?: any[]
  onChange: (content: string) => void
  onSave: () => void
  onRollback?: () => void
  onAcceptPatch: (patchId: string) => void
  onRejectPatch: (patchId: string) => void
  onCloseDiff: () => void
  onCursorMove: (line: number, col: number) => void
}

function guessMonacoLang(filePath: string): string {
  const low = filePath.toLowerCase()
  if (low.endsWith('.json')) return 'json'
  if (low.endsWith('.md')) return 'markdown'
  if (low.endsWith('.py')) return 'python'
  if (low.endsWith('.ts') || low.endsWith('.tsx')) return 'typescript'
  if (low.endsWith('.js')) return 'javascript'
  if (low.endsWith('.xml') || low.endsWith('.uvprojx')) return 'xml'
  if (low.endsWith('.yaml') || low.endsWith('.yml')) return 'yaml'
  if (low.endsWith('.ioc') || low.endsWith('.ini') || low.endsWith('.ld')) return 'ini'
  if (low.endsWith('.cpp') || low.endsWith('.hpp') || low.endsWith('.cc')) return 'cpp'
  return 'c'
}

export const MonacoEditorPane: React.FC<Props> = ({
  tab,
  activePatch,
  jumpLine,
  hardfaultLine,
  diagnostics,
  onChange,
  onSave,
  onRollback,
  onAcceptPatch,
  onRejectPatch,
  onCloseDiff,
  onCursorMove,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null)
  const editorRef = useRef<monaco.editor.IStandaloneCodeEditor | null>(null)
  const diffRef = useRef<monaco.editor.IStandaloneDiffEditor | null>(null)
  const decoRef = useRef<string[]>([])
  const suppressChange = useRef(false)

  // Normal Code Editor lifecycle
  useEffect(() => {
    if (activePatch || !tab || !containerRef.current) return
    if (diffRef.current) {
      diffRef.current.dispose()
      diffRef.current = null
    }
    if (!editorRef.current) {
      editorRef.current = monaco.editor.create(containerRef.current, {
        value: tab.content,
        language: tab.language || 'c',
        theme: 'vs-dark',
        automaticLayout: true,
        fontSize: 13,
        fontFamily: 'Consolas, "Cascadia Code", "Courier New", monospace',
        minimap: { enabled: true },
        scrollBeyondLastLine: false,
        renderWhitespace: 'selection',
        bracketPairColorization: { enabled: true },
      })
      editorRef.current.onDidChangeModelContent(() => {
        if (!suppressChange.current && editorRef.current) {
          onChange(editorRef.current.getValue())
        }
      })
      editorRef.current.onDidChangeCursorPosition((e) => {
        onCursorMove(e.position.lineNumber, e.position.column)
      })
      editorRef.current.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyS, () => {
        onSave()
      })
    } else {
      const model = editorRef.current.getModel()
      if (model) {
        monaco.editor.setModelLanguage(model, tab.language || 'c')
        if (model.getValue() !== tab.content) {
          suppressChange.current = true
          model.setValue(tab.content)
          suppressChange.current = false
        }
      }
    }
  }, [tab?.path, activePatch])

  // Keep external updates synced (e.g. after accepting a patch)
  useEffect(() => {
    if (!activePatch && tab && editorRef.current) {
      const cur = editorRef.current.getValue()
      if (cur !== tab.content) {
        suppressChange.current = true
        editorRef.current.setValue(tab.content)
        suppressChange.current = false
      }
    }
  }, [tab?.content, activePatch])

  // Jump to symbol / search hit line
  useEffect(() => {
    if (!activePatch && jumpLine && editorRef.current) {
      editorRef.current.revealLineInCenter(jumpLine.line)
      editorRef.current.setPosition({ lineNumber: jumpLine.line, column: 1 })
      editorRef.current.focus()
    }
  }, [jumpLine, activePatch])

  // Highlight HardFault source line
  useEffect(() => {
    if (!activePatch && editorRef.current) {
      if (hardfaultLine && hardfaultLine > 0) {
        decoRef.current = editorRef.current.deltaDecorations(decoRef.current, [
          {
            range: new monaco.Range(hardfaultLine, 1, hardfaultLine, 1),
            options: { isWholeLine: true, className: 'monaco-fault-line' },
          },
        ])
      } else {
        decoRef.current = editorRef.current.deltaDecorations(decoRef.current, [])
      }
    }
  }, [hardfaultLine, tab?.path, activePatch])

  // Render GCC compile error/warning squiggly markers inside Monaco (VS Code Markers parity)
  useEffect(() => {
    if (activePatch || !editorRef.current || !tab) return
    const model = editorRef.current.getModel()
    if (!model) return
    const normTab = tab.path.replace(/\\/g, '/').toLowerCase()
    const markers: monaco.editor.IMarkerData[] = (diagnostics || [])
      .filter((d) => {
        const df = String(d.file || '').replace(/\\/g, '/').toLowerCase()
        return df && (normTab.endsWith(df) || df.endsWith(normTab) || df.endsWith('/' + tab.name.toLowerCase()) || df === tab.name.toLowerCase())
      })
      .map((d) => {
        const line = Math.max(1, Number(d.line) || 1)
        const col = Math.max(1, Number(d.col) || 1)
        const sev =
          d.severity === 'error'
            ? monaco.MarkerSeverity.Error
            : d.severity === 'warning'
            ? monaco.MarkerSeverity.Warning
            : monaco.MarkerSeverity.Info
        return {
          startLineNumber: line,
          startColumn: col,
          endLineNumber: line,
          endColumn: col + 24,
          severity: sev,
          message: String(d.message || 'Compiler diagnostic'),
          source: 'gcc',
        }
      })
    monaco.editor.setModelMarkers(model, 'gcc', markers)
  }, [diagnostics, tab?.path, tab?.name, activePatch])

  // DiffEditor lifecycle (Cursor-style AI patch review!)
  useEffect(() => {
    if (!activePatch || !containerRef.current) return
    if (editorRef.current) {
      editorRef.current.dispose()
      editorRef.current = null
    }
    if (diffRef.current) {
      diffRef.current.dispose()
      diffRef.current = null
    }
    const diff = monaco.editor.createDiffEditor(containerRef.current, {
      theme: 'vs-dark',
      automaticLayout: true,
      renderSideBySide: true,
      readOnly: true,
      fontSize: 13,
      fontFamily: 'Consolas, "Cascadia Code", monospace',
      scrollBeyondLastLine: false,
    })
    const lang = guessMonacoLang(activePatch.rel_path)
    const orig = monaco.editor.createModel(activePatch.original_content, lang)
    const mod = monaco.editor.createModel(activePatch.proposed_content, lang)
    diff.setModel({ original: orig, modified: mod })
    diffRef.current = diff
    return () => {
      diff.dispose()
      orig.dispose()
      mod.dispose()
      diffRef.current = null
    }
  }, [activePatch?.patch_id])

  // Clean unmount
  useEffect(() => {
    return () => {
      editorRef.current?.dispose()
      diffRef.current?.dispose()
    }
  }, [])

  if (activePatch) {
    return (
      <div className="flex flex-col h-full w-full bg-[#1e1e1e]">
        <div className="flex items-center justify-between px-3 py-1.5 bg-[#2d2417] border-b border-[#6e5225] text-xs">
          <div className="flex items-center gap-2 truncate">
            <span className="px-1.5 py-0.5 rounded bg-amber-600/30 text-amber-300 font-semibold">AI Diff 审批</span>
            <span className="text-[#f0f0f0] font-medium truncate">{activePatch.title}</span>
            <span className="text-[#aaaaaa] truncate">— {activePatch.rel_path} ({activePatch.encoding.toUpperCase()})</span>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              onClick={() => onAcceptPatch(activePatch.patch_id)}
              className="flex items-center gap-1 px-2.5 py-1 rounded bg-emerald-600 hover:bg-emerald-500 text-white font-medium"
            >
              <Check size={13} /> 接受修改 Accept
            </button>
            <button
              onClick={() => onRejectPatch(activePatch.patch_id)}
              className="flex items-center gap-1 px-2.5 py-1 rounded bg-rose-700 hover:bg-rose-600 text-white font-medium"
            >
              <X size={13} /> 拒绝 Reject
            </button>
            <button onClick={onCloseDiff} className="px-2 py-1 rounded bg-[#3c3c3c] hover:bg-[#4a4a4a] text-[#ddd]">
              返回编辑
            </button>
          </div>
        </div>
        <div ref={containerRef} className="flex-1 min-h-0 w-full" />
      </div>
    )
  }

  if (!tab) {
    return (
      <div className="h-full w-full flex flex-col items-center justify-center bg-[#1e1e1e] text-[#858585] gap-2">
        <FileCode2 size={44} className="opacity-35" />
        <div className="text-sm">点灯大师 (BlinkMaster) 离线代码工作台</div>
        <div className="text-xs opacity-75">从左侧选择 STM32 / Keil 工程文件即可浏览与编辑（自适应 GBK / UTF-8）</div>
      </div>
    )
  }

  return (
    <div className="flex flex-col h-full w-full bg-[#1e1e1e]">
      <div className="flex items-center justify-between px-3 py-1 bg-[#252526] border-b border-[#333337] text-[11px] text-[#9d9d9d]">
        <div className="flex items-center gap-2">
          <span>{tab.path}</span>
          <span className="px-1.5 py-0.2 rounded bg-[#007acc]/20 text-[#4fc1ff] uppercase">{tab.encoding}</span>
          {tab.dirty && <span className="text-amber-400">● 未保存</span>}
        </div>
        <div className="flex items-center gap-1.5">
          {onRollback && (
            <button
              onClick={onRollback}
              className="flex items-center gap-1 px-2 py-0.5 rounded bg-[#333337] hover:bg-[#4a4a50] text-[#ddd]"
              title="从最近一次 .bak 快照回滚该文件"
            >
              <RotateCcw size={11} /> 回滚快照
            </button>
          )}
          <button
            onClick={onSave}
            className="flex items-center gap-1 px-2 py-0.5 rounded bg-[#333337] hover:bg-[#007acc] text-[#e0e0e0]"
            title="Ctrl+S 无损按原编码保存"
          >
            <Save size={12} /> 保存
          </button>
        </div>
      </div>
      <div ref={containerRef} className="flex-1 min-h-0 w-full" />
    </div>
  )
}
