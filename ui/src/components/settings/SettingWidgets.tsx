import React from 'react'
import { Activity, Bot, Cpu, FileCode2, PlugZap, RotateCcw, Sliders } from 'lucide-react'
import { AppSettings, SettingsSectionId } from '../../types'

export const SETTINGS_INPUT_CLS =
  'px-2.5 py-1.5 rounded bg-[#141416] border border-[#3c3c42] focus:border-[#007acc] outline-none text-[12px] text-[#e8e8e8]'

export const TOC_ITEMS: { id: SettingsSectionId; label: string; sub: string; icon: React.ReactNode }[] = [
  { id: 'ai_models', label: 'AI 战队与多模型', sub: '中转站 / 凭据 / 五角色', icon: <Bot size={14} /> },
  { id: 'ai_skills_mcp', label: 'AI 技能、护栏与 MCP', sub: 'SKILL.md / 安全边界', icon: <PlugZap size={14} /> },
  { id: 'editor', label: '文本编辑器', sub: 'Monaco / 编码 / Diff', icon: <FileCode2 size={14} /> },
  { id: 'workbench', label: '工作台与界面', sub: '外观 / 缩放 / 布局', icon: <Sliders size={14} /> },
  { id: 'serial', label: '串口与示波器', sub: 'VOFA+ / 遥测 / UDP', icon: <Activity size={14} /> },
  { id: 'toolchains', label: '工具链与外部 EDA', sub: 'GCC / JLCEDA / AD', icon: <Cpu size={14} /> },
]

export const RELAY_PRESETS = [
  { label: 'RiverNexus', url: 'https://rivernexus.vip/v1' },
  { label: 'DeepSeek 官方', url: 'https://api.deepseek.com/v1' },
  { label: 'SiliconFlow', url: 'https://api.siliconflow.cn/v1' },
  { label: 'OpenRouter', url: 'https://openrouter.ai/api/v1' },
  { label: '本地 Ollama', url: 'http://127.0.0.1:11434/v1' },
]

interface RowProps {
  sectionLabel: string
  title: string
  keyPath: string
  description: string
  modified: boolean
  onReset: () => void
  children: React.ReactNode
}

export const SettingRow: React.FC<RowProps> = ({
  sectionLabel, title, keyPath, description, modified, onReset, children,
}) => (
  <div
    className={`group relative pl-4 pr-3 py-3 rounded-r border border-transparent hover:border-[#333338] hover:bg-[#222226] transition-colors ${
      modified ? 'border-l-2 border-l-[#007acc] bg-[#1b2229]/60' : 'border-l-2 border-l-transparent'
    }`}
  >
    <div className="flex items-start justify-between gap-2">
      <div className="min-w-0">
        <div className="flex items-center gap-1.5 flex-wrap">
          <span className="text-[11px] text-[#8d8d94]">{sectionLabel}:</span>
          <span className="text-[12.5px] font-semibold text-[#ececec]">{title}</span>
          <code className="text-[10px] px-1.5 py-0.2 rounded bg-[#141416] text-[#7ec4ff] border border-[#2d2d34]">{keyPath}</code>
        </div>
        <div className="text-[11px] text-[#9e9ea6] mt-0.5 leading-relaxed">{description}</div>
      </div>
      {modified && (
        <button
          onClick={onReset}
          title={`重置 ${keyPath} 为默认值`}
          className="shrink-0 p-1 rounded text-[#8d8d94] hover:text-white hover:bg-[#333338]"
        >
          <RotateCcw size={12} />
        </button>
      )}
    </div>
    <div className="mt-2">{children}</div>
  </div>
)

export function countModified(settings: AppSettings, defaults: AppSettings): Record<SettingsSectionId, number> {
  const diffSection = <T extends Record<string, any>>(a: T, b: T) =>
    Object.keys(b).filter((k) => a[k] !== b[k]).length

  let diffAiModels = 0
  if (settings.ai.temperature !== defaults.ai.temperature) diffAiModels++
  if (settings.ai.maxTokens !== defaults.ai.maxTokens) diffAiModels++
  if (settings.ai.maxToolRounds !== defaults.ai.maxToolRounds) diffAiModels++
  if (settings.ai.enableThinkingStream !== defaults.ai.enableThinkingStream) diffAiModels++
  if (settings.ai.enableVisionMultimodal !== defaults.ai.enableVisionMultimodal) diffAiModels++
  if (settings.ai.globalSystemPrompt !== defaults.ai.globalSystemPrompt) diffAiModels++
  if (JSON.stringify(settings.ai.rolePrompts) !== JSON.stringify(defaults.ai.rolePrompts)) diffAiModels++

  let diffSkills = 0
  if (settings.ai.autoInjectSkills !== defaults.ai.autoInjectSkills) diffSkills++
  if ((settings.ai.disabledSkills || []).length > 0) diffSkills++

  return {
    editor: diffSection(settings.editor, defaults.editor),
    workbench: diffSection(settings.workbench, defaults.workbench),
    ai_models: diffAiModels,
    ai_skills_mcp: diffSkills,
    serial: diffSection(settings.serial, defaults.serial),
    toolchains: diffSection(settings.toolchains, defaults.toolchains),
  }
}
