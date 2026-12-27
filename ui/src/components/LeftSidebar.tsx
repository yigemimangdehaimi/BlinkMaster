import React, { useEffect, useState } from 'react'
import { SymbolItem, WorkspaceData } from '../types'
import { EdaSpicePanel, EnvDoctorPanel, McpPanel } from './sidebar/EdaSpiceMcpEnvPanels'
import { ExplorerPanel, SearchPanel } from './sidebar/ExplorerSearchPanels'
import { McuDebugPanel } from './sidebar/McuDebugPanel'

export type ActivityView = 'explorer' | 'search' | 'mcu' | 'eda_spice' | 'mcp' | 'env'

interface Props {
  view: ActivityView
  workspace: WorkspaceData | null
  symbols: SymbolItem[]
  envInfo: any
  aiToolsData: any
  defaultTreeMode?: 'keil' | 'physical'
  onOpenFile: (path: string, line?: number) => void
  onJumpLine: (line: number) => void
  onBuild: () => Promise<any>
  onFlash: () => Promise<any>
  onDecodeFault: () => Promise<any>
  onRunSpice: (circuit: string, r: number, c: number, l: number) => Promise<any>
  onCalcStackup: (id: string, w: number, g: number) => Promise<any>
  onAuditEda: () => Promise<any>
  onSearch: (q: string) => Promise<any[]>
}

export const LeftSidebar: React.FC<Props> = ({
  view, workspace, symbols, envInfo, aiToolsData, defaultTreeMode = 'keil',
  onOpenFile, onJumpLine, onBuild, onFlash, onDecodeFault, onRunSpice, onCalcStackup, onAuditEda, onSearch,
}) => {
  const [treeMode, setTreeMode] = useState<'keil' | 'physical'>(defaultTreeMode)
  useEffect(() => { setTreeMode(defaultTreeMode) }, [defaultTreeMode])

  return (
    <div className="h-full w-full flex flex-col bg-[#252526] border-r border-[#333337] text-xs overflow-hidden">
      {view === 'explorer' && (
        <ExplorerPanel
          workspace={workspace}
          symbols={symbols}
          treeMode={treeMode}
          onTreeModeChange={setTreeMode}
          onOpenFile={onOpenFile}
          onJumpLine={onJumpLine}
        />
      )}
      {view === 'search' && <SearchPanel onSearch={onSearch} onOpenFile={onOpenFile} />}
      {view === 'mcu' && <McuDebugPanel onBuild={onBuild} onFlash={onFlash} onDecodeFault={onDecodeFault} />}
      {view === 'eda_spice' && <EdaSpicePanel onRunSpice={onRunSpice} onCalcStackup={onCalcStackup} onAuditEda={onAuditEda} />}
      {view === 'mcp' && <McpPanel aiToolsData={aiToolsData} />}
      {view === 'env' && <EnvDoctorPanel envInfo={envInfo} />}
    </div>
  )
}
