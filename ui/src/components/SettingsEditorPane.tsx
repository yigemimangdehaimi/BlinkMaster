import React, { useEffect, useMemo, useRef, useState } from 'react'
import * as monaco from 'monaco-editor'
import { Code2, Lock, RotateCcw, Search } from 'lucide-react'
import { AppSettings, SettingsSectionId, SkillDetailItem } from '../../types'
import { AiModelsSection } from './settings/AiModelsSection'
import { AiSkillsMcpSection } from './settings/AiSkillsMcpSection'
import { IdeHardwareSections } from './settings/IdeHardwareSections'
import { TOC_ITEMS, countModified } from './settings/SettingWidgets'

interface Props {
  settings: AppSettings
  defaults: AppSettings
  squadCfg: any
  skills: SkillDetailItem[]
  envInfo: any
  aiToolsData: any
  settingsFile: string
  initialSection?: SettingsSectionId
  initialJsonMode?: boolean
  onSaveSettings: (patch: any, opts?: { replaceAll?: boolean; resetKey?: string; squad?: any }) => Promise<any>
  onRefreshEnv: () => Promise<void>
  onSkillsUpdated: (next: SkillDetailItem[]) => void
  onNotify: (msg: string) => void
}

export const SettingsEditorPane: React.FC<Props> = ({
  settings, defaults, squadCfg, skills, envInfo, aiToolsData, settingsFile,
  initialSection = 'ai_models', initialJsonMode = false,
  onSaveSettings, onRefreshEnv, onSkillsUpdated, onNotify,
}) => {
  const [section, setSection] = useState<SettingsSectionId>(initialSection)
  const [jsonMode, setJsonMode] = useState(initialJsonMode)
  const [search, setSearch] = useState('')
  const [onlyModified, setOnlyModified] = useState(false)
  const [jsonErr, setJsonErr] = useState<string | null>(null)
  const jsonContainerRef = useRef<HTMLDivElement | null>(null)
  const jsonEditorRef = useRef<monaco.editor.IStandaloneCodeEditor | null>(null)

  useEffect(() => { setSection(initialSection) }, [initialSection])
  useEffect(() => { setJsonMode(initialJsonMode) }, [initialJsonMode])

  useEffect(() => {
    if (!jsonMode || !jsonContainerRef.current) return
    const ed = monaco.editor.create(jsonContainerRef.current, {
      value: JSON.stringify(settings, null, 2),
      language: 'json',
      theme: 'vs-dark',
      automaticLayout: true,
      fontSize: settings.editor.fontSize,
      fontFamily: settings.editor.fontFamily,
      tabSize: 2,
      minimap: { enabled: false },
      scrollBeyondLastLine: false,
    })
    jsonEditorRef.current = ed
    setJsonErr(null)
    return () => {
      ed.dispose()
      jsonEditorRef.current = null
    }
  }, [jsonMode])

  useEffect(() => {
    if (jsonMode && jsonEditorRef.current) {
      const next = JSON.stringify(settings, null, 2)
      if (jsonEditorRef.current.getValue() !== next) jsonEditorRef.current.setValue(next)
    }
  }, [settings, jsonMode])

  const modCounts = useMemo(() => countModified(settings, defaults), [settings, defaults])
  const totalModified = Object.values(modCounts).reduce((a, b) => a + b, 0)
  const q = search.trim().toLowerCase()
  const isSearching = q.length > 0 || onlyModified

  const showRow = (sec: SettingsSectionId, text: string, modified: boolean) => {
    if (onlyModified && !modified) return false
    if (q) return text.toLowerCase().includes(q)
    return section === sec
  }

  const saveField = async (patch: any) => { await onSaveSettings(patch) }
  const resetOne = async (dotted: string) => {
    await onSaveSettings({}, { resetKey: dotted })
    onNotify(`已恢复默认：${dotted}`)
  }

  const applyJsonSettings = async () => {
    try {
      const parsed = JSON.parse(jsonEditorRef.current?.getValue() || '{}')
      setJsonErr(null)
      await onSaveSettings(parsed, { replaceAll: true })
      onNotify('已校验并应用 settings.json')
    } catch (err: any) {
      setJsonErr(`JSON 语法错误：${err?.message || err}`)
    }
  }

  return (
    <div className="h-full w-full flex flex-col bg-[#1e1e1e] text-[#cccccc] overflow-hidden">
      <div className="px-4 py-2.5 bg-[#252526] border-b border-[#333337] flex items-center gap-3 shrink-0">
        <div className="flex-1 relative">
          <Search size={14} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-[#858585]" />
          <input
            value={search}
            onChange={(e) => {
              const v = e.target.value
              if (v.trim() === '@modified') { setOnlyModified(true); setSearch('') }
              else setSearch(v)
            }}
            placeholder="搜索全部 IDE 与 AI 设置 (例如 fontSize, temperature, ngspice, 或 @modified)…"
            className="w-full pl-8 pr-3 py-1.5 rounded bg-[#181818] border border-[#3c3c42] focus:border-[#007acc] outline-none text-[12px] text-[#eee]"
          />
        </div>
        <button onClick={() => setOnlyModified((v) => !v)} className={`px-2.5 py-1.5 rounded text-[11px] border shrink-0 transition ${onlyModified ? 'bg-[#007acc]/30 border-[#007acc] text-white' : 'bg-[#1e1e1e] border-[#3c3c42] text-[#bbb] hover:bg-[#2d2d32]'}`}>
          @modified ({totalModified})
        </button>
        <button onClick={() => setJsonMode((m) => !m)} className="px-2.5 py-1.5 rounded bg-[#2d2d32] hover:bg-[#3a3a42] border border-[#44444c] text-[#e6e6e6] text-[11px] flex items-center gap-1.5 shrink-0">
          <Code2 size={13} className="text-[#4fc1ff]" />
          {jsonMode ? '返回图形设置 (UI)' : '打开设置 (JSON)'}
        </button>
        <button onClick={async () => { await onSaveSettings({}, { resetKey: '*' }); onNotify('已恢复全部默认设置（加密 API Key 保留不变）') }} className="px-2.5 py-1.5 rounded bg-[#2d2d32] hover:bg-rose-900/50 border border-[#44444c] text-[#ddd] text-[11px] flex items-center gap-1 shrink-0">
          <RotateCcw size={12} /> 恢复默认
        </button>
      </div>

      {jsonMode ? (
        <div className="flex-1 flex flex-col min-h-0">
          <div className="px-4 py-1.5 bg-[#1b1b1f] border-b border-[#333337] flex items-center justify-between gap-2 text-[11px] shrink-0">
            <span className="text-[#999] truncate font-mono">{settingsFile || 'config/settings.json'}（严禁写入明文 API Key，密钥仅存 Windows 加密库）</span>
            <div className="flex items-center gap-2 shrink-0">
              {jsonErr && <span className="text-rose-400">{jsonErr}</span>}
              <button onClick={applyJsonSettings} className="px-3 py-1 rounded bg-[#007acc] hover:bg-[#1a8cd8] text-white font-medium">保存并应用 JSON</button>
            </div>
          </div>
          <div ref={jsonContainerRef} className="flex-1 min-h-0 w-full" />
        </div>
      ) : (
        <div className="flex-1 flex min-h-0 overflow-hidden">
          <div className="w-52 shrink-0 border-r border-[#333337] bg-[#1a1a1d] overflow-y-auto py-2 px-2 space-y-0.5">
            <div className="px-2 pb-1.5 text-[10px] uppercase tracking-wider text-[#7f7f87] font-semibold">设置分类 (User)</div>
            {TOC_ITEMS.map((item) => {
              const active = !isSearching && section === item.id
              const mc = modCounts[item.id]
              return (
                <button
                  key={item.id}
                  onClick={() => { setSearch(''); setOnlyModified(false); setSection(item.id) }}
                  className={`w-full text-left px-2.5 py-2 rounded-r flex items-start gap-2 transition-colors ${active ? 'bg-[#2a2d32] text-white border-l-2 border-l-[#007acc]' : 'text-[#b6b6be] hover:bg-[#232328] border-l-2 border-l-transparent'}`}
                >
                  <span className={`mt-0.5 shrink-0 ${active ? 'text-[#4fc1ff]' : 'text-[#85858d]'}`}>{item.icon}</span>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-1">
                      <span className="text-[12px] font-medium truncate">{item.label}</span>
                      {mc > 0 && <span className="text-[9.5px] px-1.5 rounded-full bg-[#007acc]/30 text-[#7ec4ff] font-mono">{mc}</span>}
                    </div>
                    <div className="text-[10px] text-[#7c7c85] truncate">{item.sub}</div>
                  </div>
                </button>
              )
            })}
            <div className="mt-4 mx-2 p-2 rounded bg-[#141416] border border-[#2c2c32] text-[10px] text-[#8a8a92] space-y-1">
              <div className="flex items-center gap-1 text-emerald-300 font-medium"><Lock size={10} /> 安全存储承诺</div>
              <div>IDE 偏好保存在 `settings.json`；所有 API Key 经 Windows 凭据管理器 / DPAPI 加密隔离。</div>
            </div>
          </div>

          <div className="flex-1 overflow-y-auto px-6 py-4 space-y-3">
            {(section === 'ai_models' || isSearching) && (
              <AiModelsSection
                settings={settings}
                defaults={defaults}
                squadCfg={squadCfg}
                isSearching={isSearching}
                showRow={showRow}
                saveField={saveField}
                resetOne={resetOne}
                onSaveSquad={async (squad) => { await onSaveSettings({}, { squad }) }}
                onNotify={onNotify}
              />
            )}
            {(section === 'ai_skills_mcp' || isSearching) && (
              <AiSkillsMcpSection
                settings={settings}
                defaults={defaults}
                skills={skills}
                aiToolsData={aiToolsData}
                isSearching={isSearching}
                showRow={showRow}
                saveField={saveField}
                resetOne={resetOne}
                onSkillsUpdated={onSkillsUpdated}
                onNotify={onNotify}
              />
            )}
            <IdeHardwareSections
              settings={settings}
              defaults={defaults}
              envInfo={envInfo}
              section={section}
              isSearching={isSearching}
              showRow={showRow}
              saveField={saveField}
              resetOne={resetOne}
              onRefreshEnv={onRefreshEnv}
              onNotify={onNotify}
            />
          </div>
        </div>
      )}
    </div>
  )
}
