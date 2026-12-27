import React from 'react'
import {
  Check, ClipboardList, Cpu, FileDiff, Files, FolderOpen,
  Lightbulb, OctagonX, PlugZap, Search, Settings, Wrench, X, Zap,
} from 'lucide-react'
import { SettingsSectionId, StagedPatch } from '../../types'
import { ActivityView } from '../LeftSidebar'

export const WorkbenchTitleBar: React.FC<{
  workspaceName?: string
  toast: string | null
  isEstop: boolean
  onOpenProject: () => void
  onOpenWizard: () => void
  onOpenQuickSearch: () => void
  onOpenSettings: (sec: SettingsSectionId) => void
  onResetEstop: () => void
  onTriggerEstop: () => void
}> = ({
  workspaceName, toast, isEstop,
  onOpenProject, onOpenWizard, onOpenQuickSearch, onOpenSettings, onResetEstop, onTriggerEstop,
}) => (
  <div className="h-8 bg-[#1f1f23] border-b border-[#333337] flex items-center justify-between gap-2 px-3 text-xs shrink-0">
    <div className="flex items-center gap-2 font-semibold text-[#e6e6e6] shrink-0">
      <Lightbulb size={14} className="text-[#ffd23f]" />
      <span>点灯大师</span>
      <button onClick={onOpenProject} className="flex items-center gap-1 px-2 py-0.5 rounded bg-[#2d2d30] hover:bg-[#3c3c40] text-[#ddd] text-[11px] font-normal" title="打开本地 Keil / STM32CubeIDE / CMake 工程">
        <FolderOpen size={12} className="text-[#dcb67a]" /> 打开工程
      </button>
      <button onClick={onOpenWizard} className="flex items-center gap-1 px-2 py-0.5 rounded bg-[#007acc]/30 hover:bg-[#007acc]/55 border border-[#007acc]/50 text-[#9cdcfe] text-[11px] font-normal" title="从一句话需求拆解电源树、引脚预算与真实立创商城 BOM">
        <ClipboardList size={12} /> 需求拆解与选型
      </button>
    </div>

    <button onClick={onOpenQuickSearch} className="flex-1 max-w-md h-5.5 py-0.5 px-3 rounded bg-[#2a2a2e] hover:bg-[#333338] border border-[#3e3e44] text-[11px] text-[#9d9d9d] flex items-center justify-center gap-2 truncate" title="Ctrl+P 搜索文件 · Ctrl+Shift+O 跳符号 · Ctrl+Shift+P 命令面板">
      <Search size={11} />
      <span className="truncate">{workspaceName || 'BlinkMaster'} — 搜索文件 (Ctrl+P) / &gt; 命令面板</span>
    </button>

    <div className="flex items-center gap-2 shrink-0">
      {toast && <span className="px-2 py-0.5 rounded bg-emerald-700/40 text-emerald-200 text-[11px] max-w-xs truncate">{toast}</span>}
      <button onClick={() => onOpenSettings('ai_models')} className="flex items-center gap-1 px-2 py-0.5 rounded bg-[#2d2d30] hover:bg-[#3c3c40] text-[#ddd] text-[11px]" title="打开统一设置中心 (Ctrl+,)">
        <Settings size={12} className="text-[#4fc1ff]" /> 设置
      </button>
      {isEstop && <button onClick={onResetEstop} className="px-2 py-0.5 rounded bg-amber-600 hover:bg-amber-500 text-white text-[11px] font-medium">解除急停</button>}
      <button onClick={onTriggerEstop} className="flex items-center gap-1 px-2 py-0.5 rounded bg-rose-700/85 hover:bg-rose-600 text-white text-[11px] font-medium">
        <OctagonX size={12} /> 急停
      </button>
    </div>
  </div>
)

export const ActivityBar: React.FC<{
  activity: ActivityView
  showLeft: boolean
  settingsActive: boolean
  archActive?: boolean
  onSelect: (id: ActivityView) => void
  onOpenArch: () => void
  onOpenSettings: () => void
}> = ({ activity, showLeft, settingsActive, archActive, onSelect, onOpenArch, onOpenSettings }) => {
  const btn = (id: ActivityView, icon: React.ReactNode, title: string) => (
    <button
      onClick={() => onSelect(id)}
      title={title}
      className={`w-11 h-11 flex items-center justify-center relative hover:text-white ${showLeft && activity === id ? 'text-white border-l-2 border-[#007acc]' : 'text-[#858585]'}`}
    >
      {icon}
    </button>
  )
  return (
    <div className="w-11 bg-[#181818] border-r border-[#333337] flex flex-col items-center shrink-0">
      {btn('explorer', <Files size={19} />, '工程资源管理器 (Ctrl+B)')}
      {btn('search', <Search size={19} />, '全局搜索')}
      <button onClick={onOpenArch} title="需求拆解与立创元器件选型工作台 (Ctrl+Shift+A)" className={`w-11 h-11 flex items-center justify-center relative hover:text-white ${archActive ? 'text-white border-l-2 border-[#007acc]' : 'text-[#858585]'}`}>
        <ClipboardList size={19} />
      </button>
      {btn('mcu', <Cpu size={19} />, 'MCU 构建 / 烧录 / HardFault')}
      {btn('eda_spice', <Zap size={19} />, 'libngspice 仿真 & 嘉立创叠层 / EDA 审查')}
      {btn('mcp', <PlugZap size={19} />, 'AI 自动抓数接口 & MCP Server')}
      {btn('env', <Wrench size={19} />, '首启环境体检与依赖管家')}
      <div className="mt-auto pb-1.5 flex flex-col items-center">
        <button onClick={onOpenSettings} title="管理: 统一设置 (IDE & AI) · Ctrl+," className={`w-11 h-11 flex items-center justify-center relative hover:text-white ${settingsActive ? 'text-white border-l-2 border-[#007acc]' : 'text-[#858585]'}`}>
          <Settings size={19} />
        </button>
      </div>
    </div>
  )
}

export const PendingPatchesBar: React.FC<{
  patches: StagedPatch[]
  activePatchId?: string
  onSelect: (p: StagedPatch) => void
  onAcceptAll: () => void
  onRejectAll: () => void
}> = ({ patches, activePatchId, onSelect, onAcceptAll, onRejectAll }) => (
  <div className="px-2 py-1 bg-[#2b2316] border-b border-[#6e5225] flex items-center justify-between gap-2 text-[11px] shrink-0">
    <div className="flex items-center gap-1.5 min-w-0 overflow-x-auto">
      <span className="flex items-center gap-1 text-amber-300 font-semibold shrink-0"><FileDiff size={12} /> 待审变更集 ({patches.length})</span>
      {patches.map((p) => (
        <button key={p.patch_id} onClick={() => onSelect(p)} className={`px-1.5 py-0.5 rounded shrink-0 ${activePatchId === p.patch_id ? 'bg-amber-600 text-white' : 'bg-[#3b301f] text-amber-200 hover:bg-amber-700/60'}`}>
          {p.rel_path}
        </button>
      ))}
    </div>
    <div className="flex items-center gap-1 shrink-0">
      <button onClick={onAcceptAll} className="px-2 py-0.5 rounded bg-emerald-700 hover:bg-emerald-600 text-white flex items-center gap-1"><Check size={10} /> 全部接受</button>
      <button onClick={onRejectAll} className="px-2 py-0.5 rounded bg-rose-800 hover:bg-rose-700 text-white">全部拒绝</button>
    </div>
  </div>
)

export const WorkbenchStatusBar: React.FC<{
  mcuName?: string
  port?: string
  baudrate?: number
  apiKeyConfigured?: boolean
  showBottom: boolean
  cursor: { line: number; col: number }
  encoding: string
  ngspiceOk?: boolean
  onOpenSettings: (sec: SettingsSectionId) => void
  onToggleBottom: () => void
}> = ({ mcuName, port, baudrate, apiKeyConfigured, showBottom, cursor, encoding, ngspiceOk, onOpenSettings, onToggleBottom }) => (
  <div className="h-6 bg-[#007acc] text-white text-[11px] px-3 flex items-center justify-between shrink-0">
    <div className="flex items-center gap-4">
      <button onClick={() => onOpenSettings('toolchains')} className="hover:underline" title="打开工具链与外部 EDA 设置">{mcuName || 'STM32F407VGTx'}</button>
      <button onClick={() => onOpenSettings('serial')} className="hover:underline" title="打开串口与 VOFA+ 示波器设置">{port || 'SIM-STM32-FOC'} @ {baudrate || 921600}</button>
      <button onClick={() => onOpenSettings('ai_skills_mcp')} className="hover:underline" title="打开 AI 技能、护栏与 MCP 设置">MCP 接口: /mcp 在线</button>
    </div>
    <div className="flex items-center gap-4">
      <button onClick={() => onOpenSettings('ai_models')} className="hover:underline" title="打开 AI 战队与多模型设置">{apiKeyConfigured ? 'AI: 已配加密密钥' : 'AI: 零Key本地模式'}</button>
      <button onClick={onToggleBottom} className="hover:underline">{showBottom ? '隐藏底栏' : '展开底栏'}</button>
      <span>行 {cursor.line}, 列 {cursor.col}</span>
      <button onClick={() => onOpenSettings('editor')} className="uppercase font-semibold hover:underline" title="打开文本编辑器与编码设置">{encoding}</button>
      <button onClick={() => onOpenSettings('toolchains')} className="hover:underline">{ngspiceOk ? 'ngspice-47 ✓' : 'ngspice 缺失'}</button>
    </div>
  </div>
)

export const FolderPickerModal: React.FC<{
  open: boolean
  recent: string[]
  input: string
  onInputChange: (v: string) => void
  onClose: () => void
  onOpenPath: (p: string) => void
}> = ({ open, recent, input, onInputChange, onClose, onOpenPath }) => {
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 bg-black/55 flex items-center justify-center p-4" onClick={onClose}>
      <div className="w-[520px] max-w-[95vw] bg-[#252526] border border-[#454545] rounded-md shadow-2xl p-4 space-y-3 text-xs" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between">
          <span className="font-semibold text-[#eee] flex items-center gap-1.5"><FolderOpen size={14} className="text-[#dcb67a]" /> 打开本地嵌入式工程目录</span>
          <button onClick={onClose} className="text-[#999] hover:text-white"><X size={14} /></button>
        </div>
        <div className="flex gap-1.5">
          <input value={input} onChange={(e) => onInputChange(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && onOpenPath(input)} placeholder="输入工程目录绝对路径，例如 D:\STM32IDE_workspace\MyProject" className="flex-1 px-2.5 py-1.5 rounded bg-[#141416] border border-[#3c3c3c] outline-none focus:border-[#007acc]" />
          <button onClick={() => onOpenPath(input)} className="px-3 rounded bg-[#007acc] hover:bg-[#1a8cd8] text-white font-medium">打开</button>
        </div>
        <div className="space-y-1 max-h-52 overflow-y-auto">
          <div className="text-[10.5px] text-[#999]">最近与自动发现的工程</div>
          {recent.map((rp) => (
            <button key={rp} onClick={() => onOpenPath(rp)} className="w-full text-left px-2.5 py-1.5 rounded bg-[#1e1e1e] hover:bg-[#2f3338] text-[#ddd] truncate font-mono text-[11px]">{rp}</button>
          ))}
        </div>
      </div>
    </div>
  )
}
