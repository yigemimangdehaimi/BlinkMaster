import React, { useEffect, useMemo, useRef, useState } from 'react'
import * as monaco from 'monaco-editor'
import {
  Search, Code2, RotateCcw, Lock, Zap, CheckCircle2, XCircle, Loader2,
  Bot, Sliders, Cpu, Activity, PlugZap, FileCode2, Plus, Trash2, Copy, Check,
  ChevronDown, ChevronRight, RefreshCw, ShieldCheck, BookOpen,
} from 'lucide-react'
import { AppSettings, SettingsSectionId, SkillDetailItem, SquadRole } from '../types'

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

const TOC_ITEMS: { id: SettingsSectionId; label: string; sub: string; icon: React.ReactNode }[] = [
  { id: 'ai_models', label: 'AI 战队与多模型', sub: '中转站 / 凭据 / 五角色', icon: <Bot size={14} /> },
  { id: 'ai_skills_mcp', label: 'AI 技能、护栏与 MCP', sub: 'SKILL.md / 安全边界', icon: <PlugZap size={14} /> },
  { id: 'editor', label: '文本编辑器', sub: 'Monaco / 编码 / Diff', icon: <FileCode2 size={14} /> },
  { id: 'workbench', label: '工作台与界面', sub: '外观 / 缩放 / 布局', icon: <Sliders size={14} /> },
  { id: 'serial', label: '串口与示波器', sub: 'VOFA+ / 遥测 / UDP', icon: <Activity size={14} /> },
  { id: 'toolchains', label: '工具链与外部 EDA', sub: 'GCC / JLCEDA / AD', icon: <Cpu size={14} /> },
]

const RELAY_PRESETS = [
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

const SettingRow: React.FC<RowProps> = ({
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

function countModified(settings: AppSettings, defaults: AppSettings): Record<SettingsSectionId, number> {
  const edKeys = Object.keys(defaults.editor) as (keyof AppSettings['editor'])[]
  const wbKeys = Object.keys(defaults.workbench) as (keyof AppSettings['workbench'])[]
  const serKeys = Object.keys(defaults.serial) as (keyof AppSettings['serial'])[]
  const tcKeys = Object.keys(defaults.toolchains) as (keyof AppSettings['toolchains'])[]

  const diffEd = edKeys.filter((k) => settings.editor[k] !== defaults.editor[k]).length
  const diffWb = wbKeys.filter((k) => settings.workbench[k] !== defaults.workbench[k]).length
  const diffSer = serKeys.filter((k) => settings.serial[k] !== defaults.serial[k]).length
  const diffTc = tcKeys.filter((k) => settings.toolchains[k] !== defaults.toolchains[k]).length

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
    editor: diffEd,
    workbench: diffWb,
    ai_models: diffAiModels,
    ai_skills_mcp: diffSkills,
    serial: diffSer,
    toolchains: diffTc,
  }
}

export const SettingsEditorPane: React.FC<Props> = ({
  settings,
  defaults,
  squadCfg,
  skills,
  envInfo,
  aiToolsData,
  settingsFile,
  initialSection = 'ai_models',
  initialJsonMode = false,
  onSaveSettings,
  onRefreshEnv,
  onSkillsUpdated,
  onNotify,
}) => {
  const [section, setSection] = useState<SettingsSectionId>(initialSection)
  const [jsonMode, setJsonMode] = useState(initialJsonMode)
  const [search, setSearch] = useState('')
  const [onlyModified, setOnlyModified] = useState(false)

  // AI relay & secret state
  const [baseUrl, setBaseUrl] = useState(squadCfg?.base_url || 'https://rivernexus.vip/v1')
  const [apiKeyInput, setApiKeyInput] = useState('')
  const [roleDrafts, setRoleDrafts] = useState<SquadRole[]>([])
  const [roleKeys, setRoleKeys] = useState<Record<string, string>>({})
  const [expandedRole, setExpandedRole] = useState<Record<string, boolean>>({})
  const [testingConn, setTestingConn] = useState(false)
  const [connResult, setConnResult] = useState<{ ok: boolean; latency_ms?: number; models: string[]; error?: string } | null>(null)

  // Custom skill editor state
  const [skillPreview, setSkillPreview] = useState<string | null>(null)
  const [newSkillOpen, setNewSkillOpen] = useState(false)
  const [skSlug, setSkSlug] = useState('')
  const [skName, setSkName] = useState('')
  const [skDesc, setSkDesc] = useState('')
  const [skBody, setSkBody] = useState('')

  // MCP copy state
  const [mcpCopyMode, setMcpCopyMode] = useState<'http' | 'stdio' | null>(null)
  const [rescanning, setRescanning] = useState(false)

  // Offline Monaco JSON editor refs
  const jsonContainerRef = useRef<HTMLDivElement | null>(null)
  const jsonEditorRef = useRef<monaco.editor.IStandaloneCodeEditor | null>(null)
  const [jsonErr, setJsonErr] = useState<string | null>(null)

  useEffect(() => {
    setSection(initialSection)
  }, [initialSection])

  useEffect(() => {
    setJsonMode(initialJsonMode)
  }, [initialJsonMode])

  useEffect(() => {
    if (!squadCfg) return
    if (squadCfg.base_url) setBaseUrl(squadCfg.base_url)
    if (Array.isArray(squadCfg.roles)) {
      setRoleDrafts(squadCfg.roles.map((r: SquadRole) => ({ ...r })))
    }
  }, [squadCfg])

  // Offline Monaco JSON Editor lifecycle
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
      if (jsonEditorRef.current.getValue() !== next) {
        jsonEditorRef.current.setValue(next)
      }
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

  const saveField = async (patch: any) => {
    await onSaveSettings(patch)
  }

  const resetOne = async (dotted: string) => {
    await onSaveSettings({}, { resetKey: dotted })
    onNotify(`已恢复默认：${dotted}`)
  }

  const saveSquad = async (extra?: { clear_api_key?: boolean; reset_roles?: boolean }) => {
    const rolesPayload = roleDrafts.map((r) => ({
      id: r.id,
      name: r.name,
      model: r.model,
      base_url: r.base_url || '',
      ...(roleKeys[r.id] ? { api_key: roleKeys[r.id] } : {}),
    }))
    await onSaveSettings({}, {
      squad: {
        base_url: baseUrl,
        ...(apiKeyInput.trim() ? { api_key: apiKeyInput.trim() } : {}),
        ...(extra?.clear_api_key ? { clear_api_key: true } : {}),
        ...(extra?.reset_roles ? { reset_roles: true } : { roles: rolesPayload }),
      },
    })
    setApiKeyInput('')
    setRoleKeys({})
    onNotify('AI 战队中转站与加密凭据已保存')
  }

  const testConnection = async () => {
    setTestingConn(true)
    setConnResult(null)
    try {
      const res = await fetch('/api/v1/settings/ai/test_connection', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          base_url: baseUrl,
          api_key: apiKeyInput.trim() || undefined,
        }),
      }).then((r) => r.json())
      setConnResult({
        ok: Boolean(res.ok),
        latency_ms: res.latency_ms,
        models: res.models || [],
        error: res.error,
      })
      if (res.ok) onNotify(`中转站连接成功 (${res.latency_ms}ms)，发现 ${res.count || 0} 个可用模型`)
      else onNotify(`连接失败：${res.error || '未知错误'}`)
    } catch (err: any) {
      setConnResult({ ok: false, models: [], error: String(err?.message || err) })
    } finally {
      setTestingConn(false)
    }
  }

  const toggleSkillEnabled = async (sk: SkillDetailItem) => {
    const cur = new Set(settings.ai.disabledSkills || [])
    if (sk.enabled) cur.add(sk.slug)
    else {
      cur.delete(sk.slug)
      cur.delete(sk.name)
    }
    await saveField({ ai: { disabledSkills: Array.from(cur) } })
  }

  const saveCustomSkill = async () => {
    if (!skSlug.trim() || !skBody.trim()) {
      onNotify('请填写技能标识 slug 与 SKILL.md 正文')
      return
    }
    const res = await fetch('/api/v1/settings/skills', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        action: 'save',
        slug: skSlug.trim(),
        name: skName.trim() || skSlug.trim(),
        description: skDesc.trim(),
        body: skBody,
        always_apply: true,
      }),
    }).then((r) => r.json())
    if (res.ok) {
      onSkillsUpdated(res.skills || [])
      setSkSlug('')
      setSkName('')
      setSkDesc('')
      setSkBody('')
      setNewSkillOpen(false)
      onNotify(`已保存自定义技能 ${res.slug}`)
    } else {
      onNotify(res.detail || '保存技能失败')
    }
  }

  const deleteCustomSkill = async (slug: string) => {
    const res = await fetch('/api/v1/settings/skills', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action: 'delete', slug }),
    }).then((r) => r.json())
    if (res.ok) {
      onSkillsUpdated(res.skills || [])
      onNotify(`已删除自定义技能 ${slug}`)
    }
  }

  const applyJsonSettings = async () => {
    const raw = jsonEditorRef.current?.getValue() || '{}'
    try {
      const parsed = JSON.parse(raw)
      setJsonErr(null)
      await onSaveSettings(parsed, { replaceAll: true })
      onNotify('已校验并应用 settings.json')
    } catch (err: any) {
      setJsonErr(`JSON 语法错误：${err?.message || err}`)
    }
  }

  const copyMcpCfg = (mode: 'http' | 'stdio') => {
    const obj = mode === 'http' ? aiToolsData?.mcp_config : aiToolsData?.mcp_stdio_config
    navigator.clipboard?.writeText(JSON.stringify(obj || {}, null, 2))
    setMcpCopyMode(mode)
    setTimeout(() => setMcpCopyMode(null), 1600)
    onNotify(`已复制 ${mode.toUpperCase()} MCP 配置`)
  }

  const secretLabel =
    squadCfg?.secret_backend === 'wincred'
      ? 'Windows 凭据管理器'
      : squadCfg?.secret_backend === 'dpapi'
      ? 'Windows DPAPI 加密库'
      : '尚未保存密钥'

  const discoveredModels = connResult?.models || []

  const inputCls = 'px-2.5 py-1.5 rounded bg-[#141416] border border-[#3c3c42] focus:border-[#007acc] outline-none text-[12px] text-[#e8e8e8]'

  return (
    <div className="h-full w-full flex flex-col bg-[#1e1e1e] text-[#cccccc] overflow-hidden">
      {/* Top Sticky Search & Actions Header (VS Code settingsEditor2.ts parity) */}
      <div className="px-4 py-2.5 bg-[#252526] border-b border-[#333337] flex items-center gap-3 shrink-0">
        <div className="flex-1 relative">
          <Search size={14} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-[#858585]" />
          <input
            value={search}
            onChange={(e) => {
              const v = e.target.value
              if (v.trim() === '@modified') {
                setOnlyModified(true)
                setSearch('')
              } else {
                setSearch(v)
              }
            }}
            placeholder="搜索全部 IDE 与 AI 设置 (例如 fontSize, temperature, ngspice, 或点击 @modified)…"
            className="w-full pl-8 pr-3 py-1.5 rounded bg-[#181818] border border-[#3c3c42] focus:border-[#007acc] outline-none text-[12px] text-[#eee]"
          />
        </div>

        <button
          onClick={() => setOnlyModified((v) => !v)}
          className={`px-2.5 py-1.5 rounded text-[11px] border shrink-0 transition ${
            onlyModified
              ? 'bg-[#007acc]/30 border-[#007acc] text-white'
              : 'bg-[#1e1e1e] border-[#3c3c42] text-[#bbb] hover:bg-[#2d2d32]'
          }`}
        >
          @modified ({totalModified})
        </button>

        <button
          onClick={() => setJsonMode((m) => !m)}
          className="px-2.5 py-1.5 rounded bg-[#2d2d32] hover:bg-[#3a3a42] border border-[#44444c] text-[#e6e6e6] text-[11px] flex items-center gap-1.5 shrink-0"
          title="在图形界面与 settings.json 原始配置之间切换"
        >
          <Code2 size={13} className="text-[#4fc1ff]" />
          {jsonMode ? '返回图形设置 (UI)' : '打开设置 (JSON)'}
        </button>

        <button
          onClick={async () => {
            await onSaveSettings({}, { resetKey: '*' })
            onNotify('已恢复全部默认设置（加密 API Key 保留不变）')
          }}
          className="px-2.5 py-1.5 rounded bg-[#2d2d32] hover:bg-rose-900/50 border border-[#44444c] text-[#ddd] text-[11px] flex items-center gap-1 shrink-0"
          title="将所有设置项恢复为出厂默认值"
        >
          <RotateCcw size={12} /> 恢复默认
        </button>
      </div>

      {/* Main Content Area */}
      {jsonMode ? (
        <div className="flex-1 flex flex-col min-h-0">
          <div className="px-4 py-1.5 bg-[#1b1b1f] border-b border-[#333337] flex items-center justify-between gap-2 text-[11px] shrink-0">
            <span className="text-[#999] truncate font-mono">{settingsFile || 'config/settings.json'}（严禁写入明文 API Key，密钥仅存 Windows 加密库）</span>
            <div className="flex items-center gap-2 shrink-0">
              {jsonErr && <span className="text-rose-400">{jsonErr}</span>}
              <button
                onClick={applyJsonSettings}
                className="px-3 py-1 rounded bg-[#007acc] hover:bg-[#1a8cd8] text-white font-medium"
              >
                保存并应用 JSON
              </button>
            </div>
          </div>
          <div ref={jsonContainerRef} className="flex-1 min-h-0 w-full" />
        </div>
      ) : (
        <div className="flex-1 flex min-h-0 overflow-hidden">
          {/* Left TOC Tree (VS Code tocTree.ts parity) */}
          <div className="w-52 shrink-0 border-r border-[#333337] bg-[#1a1a1d] overflow-y-auto py-2 px-2 space-y-0.5">
            <div className="px-2 pb-1.5 text-[10px] uppercase tracking-wider text-[#7f7f87] font-semibold">
              设置分类 (User)
            </div>
            {TOC_ITEMS.map((item) => {
              const active = !isSearching && section === item.id
              const mc = modCounts[item.id]
              return (
                <button
                  key={item.id}
                  onClick={() => {
                    setSearch('')
                    setOnlyModified(false)
                    setSection(item.id)
                  }}
                  className={`w-full text-left px-2.5 py-2 rounded-r flex items-start gap-2 transition-colors ${
                    active
                      ? 'bg-[#2a2d32] text-white border-l-2 border-l-[#007acc]'
                      : 'text-[#b6b6be] hover:bg-[#232328] border-l-2 border-l-transparent'
                  }`}
                >
                  <span className={`mt-0.5 shrink-0 ${active ? 'text-[#4fc1ff]' : 'text-[#85858d]'}`}>{item.icon}</span>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-1">
                      <span className="text-[12px] font-medium truncate">{item.label}</span>
                      {mc > 0 && (
                        <span className="text-[9.5px] px-1.5 rounded-full bg-[#007acc]/30 text-[#7ec4ff] font-mono">
                          {mc}
                        </span>
                      )}
                    </div>
                    <div className="text-[10px] text-[#7c7c85] truncate">{item.sub}</div>
                  </div>
                </button>
              )
            })}
            <div className="mt-4 mx-2 p-2 rounded bg-[#141416] border border-[#2c2c32] text-[10px] text-[#8a8a92] space-y-1">
              <div className="flex items-center gap-1 text-emerald-300 font-medium">
                <Lock size={10} /> 安全存储承诺
              </div>
              <div>IDE 偏好保存在本地 `settings.json`；所有 API Key 经 Windows 凭据管理器 / DPAPI 加密隔离。</div>
            </div>
          </div>

          {/* Right Settings List */}
          <div className="flex-1 overflow-y-auto px-6 py-4 space-y-3">
            <datalist id="bm-discovered-models">
              {discoveredModels.map((m) => (
                <option key={m} value={m} />
              ))}
            </datalist>

            {/* --- Section: AI 战队与多模型 --- */}
            {(section === 'ai_models' && !isSearching) && (
              <div className="p-4 rounded-md bg-[#23252a] border border-[#353840] space-y-3">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <div>
                    <div className="text-[13.5px] font-semibold text-white flex items-center gap-2">
                      <Bot size={15} className="text-[#4fc1ff]" /> OpenAI 兼容中转站与加密凭据
                    </div>
                    <div className="text-[11px] text-[#989ca6] mt-0.5">
                      支持任意 OpenAI 兼容网关（RiverNexus、DeepSeek、SiliconFlow、OpenRouter、本地 Ollama）。
                    </div>
                  </div>
                  <span className="flex items-center gap-1 text-[10.5px] px-2 py-0.5 rounded bg-[#14181f] border border-emerald-700/40 text-emerald-300">
                    <Lock size={11} /> {secretLabel}
                  </span>
                </div>

                <div className="flex flex-wrap gap-1.5">
                  {RELAY_PRESETS.map((p) => (
                    <button
                      key={p.label}
                      onClick={() => setBaseUrl(p.url)}
                      className={`px-2 py-0.5 rounded text-[10.5px] border transition ${
                        baseUrl.replace(/\/+$/, '') === p.url
                          ? 'bg-[#007acc]/30 border-[#007acc] text-white'
                          : 'bg-[#17181c] border-[#343740] text-[#b4b8c2] hover:bg-[#2a2d35]'
                      }`}
                    >
                      {p.label}
                    </button>
                  ))}
                </div>

                <div className="grid grid-cols-1 lg:grid-cols-2 gap-2.5">
                  <div className="space-y-1">
                    <label className="text-[11px] text-[#b4b8c2]">中转站 Base URL</label>
                    <input
                      value={baseUrl}
                      onChange={(e) => setBaseUrl(e.target.value)}
                      placeholder="https://rivernexus.vip/v1"
                      className={`w-full font-mono ${inputCls}`}
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="text-[11px] text-[#b4b8c2]">
                      全局 API Key {squadCfg?.api_key_configured ? `(已保存 ${squadCfg.api_key_masked})` : '(未配置时自动降级为零 Key 本地闭环)'}
                    </label>
                    <div className="flex gap-1.5">
                      <input
                        type="password"
                        value={apiKeyInput}
                        onChange={(e) => setApiKeyInput(e.target.value)}
                        placeholder={squadCfg?.api_key_configured ? '留空保持原密钥，或输入新密钥覆盖' : 'sk-...'}
                        className={`flex-1 font-mono ${inputCls}`}
                      />
                      {squadCfg?.api_key_configured && (
                        <button
                          onClick={() => saveSquad({ clear_api_key: true })}
                          className="px-2.5 rounded bg-rose-900/70 hover:bg-rose-800 text-rose-100 text-[11px] shrink-0"
                        >
                          清除
                        </button>
                      )}
                    </div>
                  </div>
                </div>

                <div className="flex items-center gap-2 flex-wrap">
                  <button
                    onClick={() => saveSquad()}
                    className="px-3.5 py-1.5 rounded bg-[#007acc] hover:bg-[#1a8cd8] text-white text-[11.5px] font-medium"
                  >
                    保存中转站与五角色配置
                  </button>
                  <button
                    onClick={testConnection}
                    disabled={testingConn}
                    className="px-3 py-1.5 rounded bg-[#2c313c] hover:bg-[#383e4c] border border-[#454b5a] text-[#ffd23f] text-[11.5px] flex items-center gap-1.5 disabled:opacity-60"
                  >
                    {testingConn ? <Loader2 size={13} className="animate-spin" /> : <Zap size={13} />}
                    测试连接并拉取模型列表
                  </button>
                  <button
                    onClick={() => saveSquad({ reset_roles: true })}
                    className="ml-auto text-[11px] text-[#7ec4ff] hover:underline"
                  >
                    恢复五角色默认模型
                  </button>
                </div>

                {connResult && (
                  <div
                    className={`p-2.5 rounded text-[11px] border ${
                      connResult.ok
                        ? 'bg-emerald-950/35 border-emerald-700/45 text-emerald-200'
                        : 'bg-rose-950/35 border-rose-700/45 text-rose-200'
                    }`}
                  >
                    <div className="flex items-center gap-1.5 font-medium">
                      {connResult.ok ? <CheckCircle2 size={13} /> : <XCircle size={13} />}
                      {connResult.ok
                        ? `连接成功 · 延迟 ${connResult.latency_ms}ms · 发现 ${connResult.models.length} 个模型`
                        : `连接失败 · ${connResult.error}`}
                    </div>
                    {connResult.models.length > 0 && (
                      <div className="mt-1.5 flex flex-wrap gap-1 max-h-20 overflow-y-auto">
                        {connResult.models.slice(0, 24).map((m) => (
                          <span key={m} className="px-1.5 py-0.5 rounded bg-[#141416] text-[#9cdcfe] font-mono text-[10px]">
                            {m}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                {/* 5-Role Matrix */}
                <div className="pt-2 border-t border-[#343740] space-y-2">
                  <div className="text-[11.5px] font-semibold text-[#e6e6e6]">五角色独立模型与专属提示词路由</div>
                  <div className="space-y-1.5">
                    {roleDrafts.map((rd, idx) => {
                      const isExp = Boolean(expandedRole[rd.id])
                      return (
                        <div key={rd.id} className="rounded bg-[#1a1c20] border border-[#30333b] overflow-hidden">
                          <div className="px-2.5 py-2 flex items-center gap-2.5 flex-wrap">
                            <button
                              onClick={() => setExpandedRole((p) => ({ ...p, [rd.id]: !p[rd.id] }))}
                              className="text-[#888] hover:text-white"
                            >
                              {isExp ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
                            </button>
                            <span className="w-2.5 h-2.5 rounded-full shrink-0" style={{ background: rd.color }} />
                            <div className="w-28 shrink-0">
                              <div className="text-[11.5px] font-semibold text-[#eee] truncate">{rd.name}</div>
                              <div className="text-[9.5px] text-[#888] truncate">{rd.has_custom_key ? '独立加密Key' : '复用全局Key'}</div>
                            </div>
                            <input
                              list="bm-discovered-models"
                              value={rd.model}
                              onChange={(e) => {
                                const val = e.target.value
                                setRoleDrafts((prev) => prev.map((it, i) => (i === idx ? { ...it, model: val } : it)))
                              }}
                              placeholder="模型 ID"
                              className={`flex-1 min-w-[180px] font-mono py-1 ${inputCls}`}
                            />
                          </div>
                          {isExp && (
                            <div className="px-3 pb-3 pt-1 border-t border-[#282b33] space-y-2 bg-[#16171a]">
                              <div className="text-[10.5px] text-[#8f94a0]">专长：{rd.specialty}</div>
                              <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                                <input
                                  value={rd.base_url || ''}
                                  onChange={(e) => {
                                    const val = e.target.value
                                    setRoleDrafts((prev) => prev.map((it, i) => (i === idx ? { ...it, base_url: val } : it)))
                                  }}
                                  placeholder="可选：该角色专属 Base URL（留空复用全局）"
                                  className={`w-full font-mono text-[11px] ${inputCls}`}
                                />
                                <input
                                  type="password"
                                  value={roleKeys[rd.id] || ''}
                                  onChange={(e) => setRoleKeys((prev) => ({ ...prev, [rd.id]: e.target.value }))}
                                  placeholder="可选：该角色专属 API Key（加密保存）"
                                  className={`w-full font-mono text-[11px] ${inputCls}`}
                                />
                              </div>
                              <div>
                                <div className="text-[10.5px] text-[#aaa] mb-1">角色附加 System Prompt（失焦保存）</div>
                                <textarea
                                  rows={2}
                                  value={settings.ai.rolePrompts[rd.id] || ''}
                                  onChange={(e) =>
                                    saveField({ ai: { rolePrompts: { ...settings.ai.rolePrompts, [rd.id]: e.target.value } } })
                                  }
                                  placeholder={`例如：作为${rd.name}，输出时优先给出寄存器地址与位域掩码…`}
                                  className={`w-full text-[11px] ${inputCls}`}
                                />
                              </div>
                            </div>
                          )}
                        </div>
                      )
                    })}
                  </div>
                </div>
              </div>
            )}

            {/* AI Generation Setting Rows */}
            {showRow('ai_models', 'ai.temperature 采样温度 temperature', settings.ai.temperature !== defaults.ai.temperature) && (
              <SettingRow
                sectionLabel="AI"
                title="采样温度 (Temperature)"
                keyPath="ai.temperature"
                description="控制模型输出随机性；嵌入式代码与寄存器排查推荐 0.1–0.3，方案头脑风暴可适当调高。"
                modified={settings.ai.temperature !== defaults.ai.temperature}
                onReset={() => resetOne('ai.temperature')}
              >
                <div className="flex items-center gap-3">
                  <input
                    type="range"
                    min={0}
                    max={1.5}
                    step={0.05}
                    value={settings.ai.temperature}
                    onChange={(e) => saveField({ ai: { temperature: Number(e.target.value) } })}
                    className="w-56 accent-[#007acc]"
                  />
                  <span className="font-mono text-[12px] text-[#7ec4ff] w-10">{settings.ai.temperature.toFixed(2)}</span>
                </div>
              </SettingRow>
            )}

            {showRow('ai_models', 'ai.maxTokens 最大输出长度 max tokens', settings.ai.maxTokens !== defaults.ai.maxTokens) && (
              <SettingRow
                sectionLabel="AI"
                title="单轮最大输出 Tokens"
                keyPath="ai.maxTokens"
                description="限制外部 LLM 单次回复的最大 Token 长度（256–16384）。"
                modified={settings.ai.maxTokens !== defaults.ai.maxTokens}
                onReset={() => resetOne('ai.maxTokens')}
              >
                <input
                  type="number"
                  min={256}
                  max={16384}
                  step={256}
                  value={settings.ai.maxTokens}
                  onChange={(e) => saveField({ ai: { maxTokens: Number(e.target.value) } })}
                  className={`w-36 font-mono ${inputCls}`}
                />
              </SettingRow>
            )}

            {showRow('ai_models', 'ai.maxToolRounds 工具调用最大轮数 tool rounds', settings.ai.maxToolRounds !== defaults.ai.maxToolRounds) && (
              <SettingRow
                sectionLabel="AI"
                title="最大 Tool-Calling 循环轮数"
                keyPath="ai.maxToolRounds"
                description="允许 AI 在单次对话中连续调用工具（抓数→分析→改码→编译）的最大轮数（1–12）。"
                modified={settings.ai.maxToolRounds !== defaults.ai.maxToolRounds}
                onReset={() => resetOne('ai.maxToolRounds')}
              >
                <input
                  type="number"
                  min={1}
                  max={12}
                  value={settings.ai.maxToolRounds}
                  onChange={(e) => saveField({ ai: { maxToolRounds: Number(e.target.value) } })}
                  className={`w-28 font-mono ${inputCls}`}
                />
              </SettingRow>
            )}

            {showRow('ai_models', 'ai.enableThinkingStream 思考过程流式 reasoning', settings.ai.enableThinkingStream !== defaults.ai.enableThinkingStream) && (
              <SettingRow
                sectionLabel="AI"
                title="显示思考过程流 (Reasoning Stream)"
                keyPath="ai.enableThinkingStream"
                description="开启后在右侧驾驶舱折叠卡片中实时展示模型的 reasoning_content 思考链。"
                modified={settings.ai.enableThinkingStream !== defaults.ai.enableThinkingStream}
                onReset={() => resetOne('ai.enableThinkingStream')}
              >
                <label className="inline-flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={settings.ai.enableThinkingStream}
                    onChange={(e) => saveField({ ai: { enableThinkingStream: e.target.checked } })}
                    className="accent-[#007acc]"
                  />
                  <span className="text-[12px]">启用思考过程流式回显</span>
                </label>
              </SettingRow>
            )}

            {showRow('ai_models', 'ai.enableVisionMultimodal 多模态审图 vision image png', settings.ai.enableVisionMultimodal !== defaults.ai.enableVisionMultimodal) && (
              <SettingRow
                sectionLabel="AI"
                title="启用多模态波形审图 (Vision)"
                keyPath="ai.enableVisionMultimodal"
                description="使用【审图 Vision】角色时自动附带 SciPy 诊断 PNG 图片；若网关不支持读图将自动降级为纯文本 KPI。"
                modified={settings.ai.enableVisionMultimodal !== defaults.ai.enableVisionMultimodal}
                onReset={() => resetOne('ai.enableVisionMultimodal')}
              >
                <label className="inline-flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={settings.ai.enableVisionMultimodal}
                    onChange={(e) => saveField({ ai: { enableVisionMultimodal: e.target.checked } })}
                    className="accent-[#007acc]"
                  />
                  <span className="text-[12px]">允许发送波形 PNG 给 Vision 角色</span>
                </label>
              </SettingRow>
            )}

            {showRow('ai_models', 'ai.globalSystemPrompt 全局提示词 system prompt', settings.ai.globalSystemPrompt !== defaults.ai.globalSystemPrompt) && (
              <SettingRow
                sectionLabel="AI"
                title="全局附加 System Prompt"
                keyPath="ai.globalSystemPrompt"
                description="会追加注入到所有 5 个 AI 角色的系统提示词中（例如团队命名规范、MISRA-C 规则、芯片型号约束）。"
                modified={settings.ai.globalSystemPrompt !== defaults.ai.globalSystemPrompt}
                onReset={() => resetOne('ai.globalSystemPrompt')}
              >
                <textarea
                  rows={3}
                  value={settings.ai.globalSystemPrompt}
                  onChange={(e) => saveField({ ai: { globalSystemPrompt: e.target.value } })}
                  placeholder="例如：所有 C 代码注释使用中文，禁用动态 malloc，PWM 死区默认保留 ≥ 800ns…"
                  className={`w-full max-w-2xl text-[11.5px] ${inputCls}`}
                />
              </SettingRow>
            )}

            {/* --- Section: AI 技能、安全护栏与 MCP --- */}
            {showRow('ai_skills_mcp', 'serial.autoExperimentAllowed 安全护栏 AI 自动激励', settings.serial.autoExperimentAllowed !== defaults.serial.autoExperimentAllowed) && (
              <SettingRow
                sectionLabel="AI Safety"
                title="允许 AI 自动下发串口激励指令"
                keyPath="serial.autoExperimentAllowed"
                description="关闭后，AI 只能执行只读抓数与源码分析，严禁自动向开发板/电机发送 step/pid 等激励命令。"
                modified={settings.serial.autoExperimentAllowed !== defaults.serial.autoExperimentAllowed}
                onReset={() => resetOne('serial.autoExperimentAllowed')}
              >
                <label className="inline-flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={settings.serial.autoExperimentAllowed}
                    onChange={(e) => saveField({ serial: { autoExperimentAllowed: e.target.checked } })}
                    className="accent-[#007acc]"
                  />
                  <ShieldCheck size={14} className={settings.serial.autoExperimentAllowed ? 'text-emerald-400' : 'text-[#777]'} />
                  <span className="text-[12px]">授权 AI 闭环实验写入（急停按钮随时最高优先阻断）</span>
                </label>
              </SettingRow>
            )}

            {showRow('ai_skills_mcp', 'ai.autoInjectSkills 技能注入 skill markdown', settings.ai.autoInjectSkills !== defaults.ai.autoInjectSkills) && (
              <SettingRow
                sectionLabel="AI Skills"
                title="自动按需注入 SKILL.md 领域规范"
                keyPath="ai.autoInjectSkills"
                description="根据用户提问和当前角色，自动将启用的内置/自定义 SKILL.md 规范注入上下文。"
                modified={settings.ai.autoInjectSkills !== defaults.ai.autoInjectSkills}
                onReset={() => resetOne('ai.autoInjectSkills')}
              >
                <label className="inline-flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={settings.ai.autoInjectSkills}
                    onChange={(e) => saveField({ ai: { autoInjectSkills: e.target.checked } })}
                    className="accent-[#007acc]"
                  />
                  <span className="text-[12px]">启用自动技能注入</span>
                </label>
              </SettingRow>
            )}

            {(section === 'ai_skills_mcp' && !isSearching) && (
              <>
                <div className="p-4 rounded-md bg-[#23252a] border border-[#353840] space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <div className="text-[13px] font-semibold text-white flex items-center gap-1.5">
                      <BookOpen size={14} className="text-purple-300" /> 技能库管理 (内置 + 用户自定义 SKILL.md)
                    </div>
                    <button
                      onClick={() => setNewSkillOpen((v) => !v)}
                      className="px-2.5 py-1 rounded bg-[#007acc] hover:bg-[#1a8cd8] text-white text-[11px] flex items-center gap-1"
                    >
                      <Plus size={12} /> 新建自定义技能
                    </button>
                  </div>

                  {newSkillOpen && (
                    <div className="p-3 rounded bg-[#16171a] border border-[#3a3d46] space-y-2">
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                        <input value={skSlug} onChange={(e) => setSkSlug(e.target.value)} placeholder="标识 slug (仅字母数字下划线，如 my-foc-rules)" className={`font-mono ${inputCls}`} />
                        <input value={skName} onChange={(e) => setSkName(e.target.value)} placeholder="技能名称（如 公司 FOC 编码规范）" className={inputCls} />
                      </div>
                      <input value={skDesc} onChange={(e) => setSkDesc(e.target.value)} placeholder="一句话描述该技能的适用场景" className={`w-full ${inputCls}`} />
                      <textarea rows={4} value={skBody} onChange={(e) => setSkBody(e.target.value)} placeholder="填写 Markdown 正文规则…" className={`w-full font-mono text-[11.5px] ${inputCls}`} />
                      <div className="flex justify-end gap-2">
                        <button onClick={() => setNewSkillOpen(false)} className="px-2.5 py-1 rounded bg-[#2d2d32] text-[#ccc] text-[11px]">取消</button>
                        <button onClick={saveCustomSkill} className="px-3 py-1 rounded bg-emerald-700 hover:bg-emerald-600 text-white text-[11px]">保存 SKILL.md</button>
                      </div>
                    </div>
                  )}

                  <div className="space-y-1.5">
                    {skills.map((sk) => (
                      <div key={sk.slug} className="rounded bg-[#191b1f] border border-[#2f323b] p-2.5">
                        <div className="flex items-center justify-between gap-2">
                          <label className="flex items-center gap-2 min-w-0 cursor-pointer">
                            <input
                              type="checkbox"
                              checked={sk.enabled}
                              onChange={() => toggleSkillEnabled(sk)}
                              className="accent-[#007acc]"
                            />
                            <span className="font-semibold text-[12px] text-[#eee] truncate">{sk.name}</span>
                            <span className={`text-[9.5px] px-1.5 rounded ${sk.source === 'user' ? 'bg-purple-900/50 text-purple-200' : 'bg-[#2a2d34] text-[#9cdcfe]'}`}>
                              {sk.source === 'user' ? '自定义' : '内置'}
                            </span>
                          </label>
                          <div className="flex items-center gap-1.5 shrink-0">
                            <button
                              onClick={() => setSkillPreview((p) => (p === sk.slug ? null : sk.slug))}
                              className="text-[10.5px] text-[#7ec4ff] hover:underline"
                            >
                              {skillPreview === sk.slug ? '收起' : '查看全文'}
                            </button>
                            {sk.source === 'user' && (
                              <button
                                onClick={() => deleteCustomSkill(sk.slug)}
                                className="p-1 rounded hover:bg-rose-900/60 text-rose-300"
                                title="删除自定义技能"
                              >
                                <Trash2 size={12} />
                              </button>
                            )}
                          </div>
                        </div>
                        {sk.description && <div className="text-[11px] text-[#9498a2] mt-1 pl-5">{sk.description}</div>}
                        {skillPreview === sk.slug && (
                          <pre className="mt-2 p-2 rounded bg-[#111215] border border-[#262932] text-[10.5px] text-[#b5cea8] whitespace-pre-wrap max-h-48 overflow-y-auto font-mono">
                            {sk.body}
                          </pre>
                        )}
                      </div>
                    ))}
                  </div>
                </div>

                {/* MCP Config Card */}
                <div className="p-4 rounded-md bg-[#23252a] border border-[#353840] space-y-2.5">
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <div className="text-[13px] font-semibold text-white flex items-center gap-1.5">
                      <PlugZap size={14} className="text-emerald-400" /> MCP 开放服务接口（15 工具）
                    </div>
                    <div className="flex items-center gap-2">
                      <button onClick={() => copyMcpCfg('http')} className="px-2.5 py-1 rounded bg-[#2d323b] hover:bg-[#3a404c] text-[#9cdcfe] text-[11px] flex items-center gap-1">
                        {mcpCopyMode === 'http' ? <Check size={12} /> : <Copy size={12} />} 复制 HTTP /mcp
                      </button>
                      <button onClick={() => copyMcpCfg('stdio')} className="px-2.5 py-1 rounded bg-[#2d323b] hover:bg-[#3a404c] text-[#dcdcaa] text-[11px] flex items-center gap-1">
                        {mcpCopyMode === 'stdio' ? <Check size={12} /> : <Copy size={12} />} 复制 Stdio
                      </button>
                    </div>
                  </div>
                  <div className="flex items-center gap-2 text-[11.5px]">
                    <span className="text-[#aaa]">首选本地监听端口：</span>
                    <input
                      type="number"
                      min={1024}
                      max={65535}
                      value={settings.toolchains.mcpPreferredPort}
                      onChange={(e) => saveField({ toolchains: { mcpPreferredPort: Number(e.target.value) } })}
                      className={`w-28 font-mono py-1 ${inputCls}`}
                    />
                    <span className="text-[10.5px] text-[#888]">（重启点灯大师后生效）</span>
                  </div>
                </div>
              </>
            )}

            {/* --- Section: 文本编辑器 Editor --- */}
            {showRow('editor', 'editor.fontSize 字体大小 font size', settings.editor.fontSize !== defaults.editor.fontSize) && (
              <SettingRow sectionLabel="Editor" title="字体大小 (Font Size)" keyPath="editor.fontSize" description="实时更新所有已打开 Monaco 代码标签页与 Diff 对比窗口的字号（px）。" modified={settings.editor.fontSize !== defaults.editor.fontSize} onReset={() => resetOne('editor.fontSize')}>
                <input type="number" min={10} max={26} value={settings.editor.fontSize} onChange={(e) => saveField({ editor: { fontSize: Number(e.target.value) } })} className={`w-24 font-mono ${inputCls}`} />
              </SettingRow>
            )}
            {showRow('editor', 'editor.fontFamily 字体 font family', settings.editor.fontFamily !== defaults.editor.fontFamily) && (
              <SettingRow sectionLabel="Editor" title="等宽字体 (Font Family)" keyPath="editor.fontFamily" description="推荐 Consolas、Cascadia Code 或 JetBrains Mono 等宽编程字体。" modified={settings.editor.fontFamily !== defaults.editor.fontFamily} onReset={() => resetOne('editor.fontFamily')}>
                <input value={settings.editor.fontFamily} onChange={(e) => saveField({ editor: { fontFamily: e.target.value } })} className={`w-full max-w-lg font-mono ${inputCls}`} />
              </SettingRow>
            )}
            {showRow('editor', 'editor.tabSize 制表符宽度 tab size', settings.editor.tabSize !== defaults.editor.tabSize) && (
              <SettingRow sectionLabel="Editor" title="制表符宽度 (Tab Size)" keyPath="editor.tabSize" description="按 Tab 键插入或显示等效的空格数量。" modified={settings.editor.tabSize !== defaults.editor.tabSize} onReset={() => resetOne('editor.tabSize')}>
                <select value={settings.editor.tabSize} onChange={(e) => saveField({ editor: { tabSize: Number(e.target.value) } })} className={inputCls}>
                  {[2, 4, 8].map((n) => <option key={n} value={n}>{n} 空格</option>)}
                </select>
              </SettingRow>
            )}
            {showRow('editor', 'editor.wordWrap 自动换行 word wrap', settings.editor.wordWrap !== defaults.editor.wordWrap) && (
              <SettingRow sectionLabel="Editor" title="自动换行 (Word Wrap)" keyPath="editor.wordWrap" description="长行是否按视口宽度自动折行显示。" modified={settings.editor.wordWrap !== defaults.editor.wordWrap} onReset={() => resetOne('editor.wordWrap')}>
                <select value={settings.editor.wordWrap} onChange={(e) => saveField({ editor: { wordWrap: e.target.value } })} className={inputCls}>
                  <option value="off">off（不换行）</option>
                  <option value="on">on（自动换行）</option>
                </select>
              </SettingRow>
            )}
            {showRow('editor', 'editor.minimap 缩略图 minimap', settings.editor.minimap !== defaults.editor.minimap) && (
              <SettingRow sectionLabel="Editor" title="显示代码缩略图 (Minimap)" keyPath="editor.minimap" description="在编辑器右侧渲染代码全局缩略导航条。" modified={settings.editor.minimap !== defaults.editor.minimap} onReset={() => resetOne('editor.minimap')}>
                <label className="inline-flex items-center gap-2 cursor-pointer">
                  <input type="checkbox" checked={settings.editor.minimap} onChange={(e) => saveField({ editor: { minimap: e.target.checked } })} className="accent-[#007acc]" />
                  <span className="text-[12px]">启用 Minimap</span>
                </label>
              </SettingRow>
            )}
            {showRow('editor', 'editor.lineNumbers 行号 line numbers', settings.editor.lineNumbers !== defaults.editor.lineNumbers) && (
              <SettingRow sectionLabel="Editor" title="行号显示模式 (Line Numbers)" keyPath="editor.lineNumbers" description="支持绝对行号、相对行号或隐藏行号。" modified={settings.editor.lineNumbers !== defaults.editor.lineNumbers} onReset={() => resetOne('editor.lineNumbers')}>
                <select value={settings.editor.lineNumbers} onChange={(e) => saveField({ editor: { lineNumbers: e.target.value } })} className={inputCls}>
                  <option value="on">on（标准行号）</option>
                  <option value="relative">relative（相对行号）</option>
                  <option value="off">off（隐藏）</option>
                </select>
              </SettingRow>
            )}
            {showRow('editor', 'editor.renderWhitespace 空白字符 whitespace', settings.editor.renderWhitespace !== defaults.editor.renderWhitespace) && (
              <SettingRow sectionLabel="Editor" title="空白字符渲染 (Render Whitespace)" keyPath="editor.renderWhitespace" description="控制空格与 Tab 指示符在代码中的可见性。" modified={settings.editor.renderWhitespace !== defaults.editor.renderWhitespace} onReset={() => resetOne('editor.renderWhitespace')}>
                <select value={settings.editor.renderWhitespace} onChange={(e) => saveField({ editor: { renderWhitespace: e.target.value } })} className={inputCls}>
                  <option value="selection">selection（仅选中区域）</option>
                  <option value="all">all（全部显示）</option>
                  <option value="none">none（隐藏）</option>
                </select>
              </SettingRow>
            )}
            {showRow('editor', 'editor.bracketPairColorization 彩虹括号 bracket', settings.editor.bracketPairColorization !== defaults.editor.bracketPairColorization) && (
              <SettingRow sectionLabel="Editor" title="括号对着色 (Bracket Pair Colorization)" keyPath="editor.bracketPairColorization" description="对嵌套的 C/C++ 大括号与圆括号进行分级着色。" modified={settings.editor.bracketPairColorization !== defaults.editor.bracketPairColorization} onReset={() => resetOne('editor.bracketPairColorization')}>
                <label className="inline-flex items-center gap-2 cursor-pointer">
                  <input type="checkbox" checked={settings.editor.bracketPairColorization} onChange={(e) => saveField({ editor: { bracketPairColorization: e.target.checked } })} className="accent-[#007acc]" />
                  <span className="text-[12px]">启用括号对着色</span>
                </label>
              </SettingRow>
            )}
            {showRow('editor', 'editor.showBreadcrumbs 面包屑 breadcrumbs', settings.editor.showBreadcrumbs !== defaults.editor.showBreadcrumbs) && (
              <SettingRow sectionLabel="Editor" title="显示路径与符号面包屑 (Breadcrumbs)" keyPath="editor.showBreadcrumbs" description="在编辑器顶部显示 文件路径 › 当前函数符号 导航条，支持点击快跳。" modified={settings.editor.showBreadcrumbs !== defaults.editor.showBreadcrumbs} onReset={() => resetOne('editor.showBreadcrumbs')}>
                <label className="inline-flex items-center gap-2 cursor-pointer">
                  <input type="checkbox" checked={settings.editor.showBreadcrumbs} onChange={(e) => saveField({ editor: { showBreadcrumbs: e.target.checked } })} className="accent-[#007acc]" />
                  <span className="text-[12px]">启用 Breadcrumbs 符号导航栏</span>
                </label>
              </SettingRow>
            )}
            {showRow('editor', 'editor.defaultEncoding 编码 gbk utf-8 encoding', settings.editor.defaultEncoding !== defaults.editor.defaultEncoding) && (
              <SettingRow sectionLabel="Editor" title="新建文件默认编码" keyPath="editor.defaultEncoding" description="已有 Keil/CubeIDE 文件始终按检测到的原编码无损回写；此项仅作用于新建文件。" modified={settings.editor.defaultEncoding !== defaults.editor.defaultEncoding} onReset={() => resetOne('editor.defaultEncoding')}>
                <select value={settings.editor.defaultEncoding} onChange={(e) => saveField({ editor: { defaultEncoding: e.target.value } })} className={inputCls}>
                  <option value="auto">auto（自动）</option>
                  <option value="utf-8">UTF-8</option>
                  <option value="gbk">GBK（Keil 兼容）</option>
                </select>
              </SettingRow>
            )}
            {showRow('editor', 'editor.createBackupSnapshots 快照 备份 bak snapshot', settings.editor.createBackupSnapshots !== defaults.editor.createBackupSnapshots) && (
              <SettingRow sectionLabel="Editor" title="保存前自动创建 .bak 快照" keyPath="editor.createBackupSnapshots" description="每次保存或接受 AI 补丁前在本地 snapshots/ 目录留存一份时间戳备份以便回滚。" modified={settings.editor.createBackupSnapshots !== defaults.editor.createBackupSnapshots} onReset={() => resetOne('editor.createBackupSnapshots')}>
                <label className="inline-flex items-center gap-2 cursor-pointer">
                  <input type="checkbox" checked={settings.editor.createBackupSnapshots} onChange={(e) => saveField({ editor: { createBackupSnapshots: e.target.checked } })} className="accent-[#007acc]" />
                  <span className="text-[12px]">开启自动快照保护</span>
                </label>
              </SettingRow>
            )}
            {showRow('editor', 'editor.diffSideBySide 差异对比 diff side by side', settings.editor.diffSideBySide !== defaults.editor.diffSideBySide) && (
              <SettingRow sectionLabel="Editor" title="AI Diff 对比视图模式" keyPath="editor.diffSideBySide" description="选择双栏并排（Side-by-Side）或单栏内联（Inline）审阅 AI 代码补丁。" modified={settings.editor.diffSideBySide !== defaults.editor.diffSideBySide} onReset={() => resetOne('editor.diffSideBySide')}>
                <select value={settings.editor.diffSideBySide ? 'side' : 'inline'} onChange={(e) => saveField({ editor: { diffSideBySide: e.target.value === 'side' } })} className={inputCls}>
                  <option value="side">并排双栏对比 (Side-by-Side)</option>
                  <option value="inline">内联单栏对比 (Inline)</option>
                </select>
              </SettingRow>
            )}

            {/* --- Section: 工作台与界面 Workbench --- */}
            {showRow('workbench', 'workbench.defaultTreeMode 资源管理器树 keil physical', settings.workbench.defaultTreeMode !== defaults.workbench.defaultTreeMode) && (
              <SettingRow sectionLabel="Workbench" title="资源管理器默认视图" keyPath="workbench.defaultTreeMode" description="切换默认使用 Keil .uvprojx 虚拟分组视图还是磁盘物理目录树。" modified={settings.workbench.defaultTreeMode !== defaults.workbench.defaultTreeMode} onReset={() => resetOne('workbench.defaultTreeMode')}>
                <select value={settings.workbench.defaultTreeMode} onChange={(e) => saveField({ workbench: { defaultTreeMode: e.target.value } })} className={inputCls}>
                  <option value="keil">Keil 分组视图 (.uvprojx)</option>
                  <option value="physical">物理目录树</option>
                </select>
              </SettingRow>
            )}
            {showRow('workbench', 'workbench.uiFontScale 缩放 scale zoom', settings.workbench.uiFontScale !== defaults.workbench.uiFontScale) && (
              <SettingRow sectionLabel="Workbench" title="界面字体缩放比例 (%)" keyPath="workbench.uiFontScale" description="针对高分屏微调全局工作台视觉缩放（85%–120%）。" modified={settings.workbench.uiFontScale !== defaults.workbench.uiFontScale} onReset={() => resetOne('workbench.uiFontScale')}>
                <div className="flex items-center gap-3">
                  <input type="range" min={85} max={120} step={5} value={settings.workbench.uiFontScale} onChange={(e) => saveField({ workbench: { uiFontScale: Number(e.target.value) } })} className="w-48 accent-[#007acc]" />
                  <span className="font-mono text-[12px] text-[#7ec4ff]">{settings.workbench.uiFontScale}%</span>
                </div>
              </SettingRow>
            )}
            {showRow('workbench', 'workbench.defaultBottomTab 底部面板 bottom panel tab', settings.workbench.defaultBottomTab !== defaults.workbench.defaultBottomTab) && (
              <SettingRow sectionLabel="Workbench" title="启动默认底部面板" keyPath="workbench.defaultBottomTab" description="打开工作台时默认聚焦的底部工具面板。" modified={settings.workbench.defaultBottomTab !== defaults.workbench.defaultBottomTab} onReset={() => resetOne('workbench.defaultBottomTab')}>
                <select value={settings.workbench.defaultBottomTab} onChange={(e) => saveField({ workbench: { defaultBottomTab: e.target.value } })} className={inputCls}>
                  <option value="scope">VOFA+ 实时示波器</option>
                  <option value="terminal">终端 Terminal</option>
                  <option value="serial">串口黑匣子</option>
                  <option value="problems">问题与故障</option>
                </select>
              </SettingRow>
            )}
            {showRow('workbench', 'workbench.confirmAcceptAllPatches 批量接受 补丁 confirm', settings.workbench.confirmAcceptAllPatches !== defaults.workbench.confirmAcceptAllPatches) && (
              <SettingRow sectionLabel="Workbench" title="批量接受全部补丁前弹出二次确认" keyPath="workbench.confirmAcceptAllPatches" description="防止误点 Working Set 的「全部接受」一次性覆盖多个源码文件。" modified={settings.workbench.confirmAcceptAllPatches !== defaults.workbench.confirmAcceptAllPatches} onReset={() => resetOne('workbench.confirmAcceptAllPatches')}>
                <label className="inline-flex items-center gap-2 cursor-pointer">
                  <input type="checkbox" checked={settings.workbench.confirmAcceptAllPatches} onChange={(e) => saveField({ workbench: { confirmAcceptAllPatches: e.target.checked } })} className="accent-[#007acc]" />
                  <span className="text-[12px]">开启二次确认提示</span>
                </label>
              </SettingRow>
            )}
            {showRow('workbench', 'workbench.restoreLastWorkspace 恢复上次工程 restore workspace', settings.workbench.restoreLastWorkspace !== defaults.workbench.restoreLastWorkspace) && (
              <SettingRow sectionLabel="Workbench" title="偏好记住最近打开工程" keyPath="workbench.restoreLastWorkspace" description="在文件夹切换器中优先置顶显示最近使用的 Keil / CubeIDE 工程目录。" modified={settings.workbench.restoreLastWorkspace !== defaults.workbench.restoreLastWorkspace} onReset={() => resetOne('workbench.restoreLastWorkspace')}>
                <label className="inline-flex items-center gap-2 cursor-pointer">
                  <input type="checkbox" checked={settings.workbench.restoreLastWorkspace} onChange={(e) => saveField({ workbench: { restoreLastWorkspace: e.target.checked } })} className="accent-[#007acc]" />
                  <span className="text-[12px]">保留最近工程历史</span>
                </label>
              </SettingRow>
            )}

            {/* --- Section: 串口与 VOFA+ 示波器 --- */}
            {showRow('serial', 'serial.defaultBaudrate 波特率 baudrate', settings.serial.defaultBaudrate !== defaults.serial.defaultBaudrate) && (
              <SettingRow sectionLabel="Serial" title="默认串口波特率" keyPath="serial.defaultBaudrate" description="连接真实 USB-TTL / ST-Link VCP 时默认选用的波特率。" modified={settings.serial.defaultBaudrate !== defaults.serial.defaultBaudrate} onReset={() => resetOne('serial.defaultBaudrate')}>
                <select value={settings.serial.defaultBaudrate} onChange={(e) => saveField({ serial: { defaultBaudrate: Number(e.target.value) } })} className={`font-mono ${inputCls}`}>
                  {[115200, 230400, 460800, 921600, 1500000, 2000000].map((b) => <option key={b} value={b}>{b}</option>)}
                </select>
              </SettingRow>
            )}
            {showRow('serial', 'serial.defaultProtocol 协议 justfloat firewater', settings.serial.defaultProtocol !== defaults.serial.defaultProtocol) && (
              <SettingRow sectionLabel="Serial" title="默认遥测帧协议" keyPath="serial.defaultProtocol" description="JustFloat 为 VOFA+ 二进制浮点帧，FireWater 为文本 CSV 帧。" modified={settings.serial.defaultProtocol !== defaults.serial.defaultProtocol} onReset={() => resetOne('serial.defaultProtocol')}>
                <select value={settings.serial.defaultProtocol} onChange={(e) => saveField({ serial: { defaultProtocol: e.target.value } })} className={inputCls}>
                  <option value="justfloat">JustFloat (VOFA+ 二进制)</option>
                  <option value="firewater">FireWater (文本 CSV)</option>
                  <option value="raw">Raw (原始文本日志)</option>
                  <option value="binary_struct">C Struct (自定义二进制结构体)</option>
                </select>
              </SettingRow>
            )}
            {showRow('serial', 'serial.scopeWindowPoints 示波器 缓冲 window points', settings.serial.scopeWindowPoints !== defaults.serial.scopeWindowPoints) && (
              <SettingRow sectionLabel="Serial" title="示波器实时窗口点数" keyPath="serial.scopeWindowPoints" description="控制底部 uPlot 实时曲线保留显示的历史采样点数（120–1500）。" modified={settings.serial.scopeWindowPoints !== defaults.serial.scopeWindowPoints} onReset={() => resetOne('serial.scopeWindowPoints')}>
                <input type="number" min={120} max={1500} step={60} value={settings.serial.scopeWindowPoints} onChange={(e) => saveField({ serial: { scopeWindowPoints: Number(e.target.value) } })} className={`w-28 font-mono ${inputCls}`} />
              </SettingRow>
            )}
            {showRow('serial', 'serial.maxTargetRpmLimit 安全限幅 转速 rpm limit', settings.serial.maxTargetRpmLimit !== defaults.serial.maxTargetRpmLimit) && (
              <SettingRow sectionLabel="Serial" title="虚拟电机目标转速安全限幅 (RPM)" keyPath="serial.maxTargetRpmLimit" description="约束 step 阶跃激励的最大绝对值，保护台架/模拟对象。" modified={settings.serial.maxTargetRpmLimit !== defaults.serial.maxTargetRpmLimit} onReset={() => resetOne('serial.maxTargetRpmLimit')}>
                <input type="number" min={100} max={20000} step={100} value={settings.serial.maxTargetRpmLimit} onChange={(e) => saveField({ serial: { maxTargetRpmLimit: Number(e.target.value) } })} className={`w-32 font-mono ${inputCls}`} />
              </SettingRow>
            )}
            {showRow('serial', 'serial.udpForwardEnabled udp 镜像 转发 vofa plotjuggler', settings.serial.udpForwardEnabled !== defaults.serial.udpForwardEnabled || settings.serial.udpForwardPort !== defaults.serial.udpForwardPort) && (
              <SettingRow sectionLabel="Serial" title="UDP 遥测镜像转发 (外部 VOFA+ / PlotJuggler)" keyPath="serial.udpForwardEnabled" description="开启后，将收到的 JustFloat 数据帧同步镜像转发至指定 UDP 地址。" modified={settings.serial.udpForwardEnabled !== defaults.serial.udpForwardEnabled || settings.serial.udpForwardPort !== defaults.serial.udpForwardPort} onReset={() => { resetOne('serial.udpForwardEnabled'); resetOne('serial.udpForwardPort') }}>
                <div className="flex items-center gap-2 flex-wrap">
                  <label className="inline-flex items-center gap-1.5 cursor-pointer mr-2">
                    <input type="checkbox" checked={settings.serial.udpForwardEnabled} onChange={(e) => saveField({ serial: { udpForwardEnabled: e.target.checked } })} className="accent-[#007acc]" />
                    <span className="text-[12px]">启用转发</span>
                  </label>
                  <input value={settings.serial.udpForwardHost} onChange={(e) => saveField({ serial: { udpForwardHost: e.target.value } })} className={`w-32 font-mono py-1 ${inputCls}`} placeholder="127.0.0.1" />
                  <span className="text-[#777]">:</span>
                  <input type="number" min={1024} max={65535} value={settings.serial.udpForwardPort} onChange={(e) => saveField({ serial: { udpForwardPort: Number(e.target.value) } })} className={`w-24 font-mono py-1 ${inputCls}`} />
                </div>
              </SettingRow>
            )}

            {/* --- Section: 工具链与外部 EDA --- */}
            {(section === 'toolchains' && !isSearching) && (
              <div className="flex items-center justify-between pb-1">
                <div className="text-[12px] text-[#a0a0aa]">留空表示自动探测；如工具安装在非默认盘符，可手动填入绝对路径覆盖。</div>
                <button
                  onClick={async () => {
                    setRescanning(true)
                    try {
                      await onRefreshEnv()
                      onNotify('已完成本地工具链与外部 EDA 重新扫描')
                    } finally {
                      setRescanning(false)
                    }
                  }}
                  className="px-2.5 py-1 rounded bg-[#2a2d34] hover:bg-[#363a44] text-[#9cdcfe] text-[11px] flex items-center gap-1"
                >
                  <RefreshCw size={12} className={rescanning ? 'animate-spin' : ''} /> 重新扫描本机
                </button>
              </div>
            )}

            {([
              { key: 'gccPath', title: 'arm-none-eabi-gcc 路径', desc: 'ARM GCC 编译器可执行文件或其 bin 目录。', env: envInfo?.local_stm32?.arm_none_eabi_gcc },
              { key: 'addr2linePath', title: 'arm-none-eabi-addr2line 路径', desc: '用于 HardFault PC/LR 源码行反查。', env: envInfo?.local_stm32?.arm_none_eabi_addr2line },
              { key: 'openocdPath', title: 'OpenOCD 路径', desc: '用于 ST-Link / CMSIS-DAP 烧录与调试。', env: envInfo?.local_stm32?.openocd },
              { key: 'cubeProgrammerPath', title: 'STM32_Programmer_CLI 路径', desc: 'ST 官方 CLI 烧录工具路径。', env: envInfo?.local_stm32?.stm32_programmer_cli },
              { key: 'jlcedaPath', title: '嘉立创 EDA Pro 安装目录', desc: '用于状态检测与快速定位外部 lceda-pro。', env: envInfo?.local_eda?.jlceda_pro },
              { key: 'altiumX2Path', title: 'Altium Designer (X2.exe) 路径', desc: '支持填入安装目录或直接填入 X2.exe 绝对路径。', env: envInfo?.local_eda?.altium_designer },
            ] as const).map((tc) => {
              const curVal = settings.toolchains[tc.key]
              const isMod = curVal !== defaults.toolchains[tc.key]
              if (!showRow('toolchains', `toolchains.${tc.key} ${tc.title} ${tc.desc}`, isMod)) return null
              return (
                <SettingRow
                  key={tc.key}
                  sectionLabel="Toolchains"
                  title={tc.title}
                  keyPath={`toolchains.${tc.key}`}
                  description={tc.desc}
                  modified={isMod}
                  onReset={() => resetOne(`toolchains.${tc.key}`)}
                >
                  <div className="space-y-1">
                    <input
                      value={curVal}
                      onChange={(e) => saveField({ toolchains: { [tc.key]: e.target.value } })}
                      placeholder={tc.env?.path ? `已自动检测到：${tc.env.path}` : '留空自动探测，或输入绝对路径'}
                      className={`w-full font-mono text-[11.5px] ${inputCls}`}
                    />
                    <div className="text-[10.5px] flex items-center gap-1.5">
                      {tc.env?.ok ? (
                        <span className="text-emerald-300 flex items-center gap-1"><CheckCircle2 size={11} /> 就绪：{tc.env.path}</span>
                      ) : (
                        <span className="text-amber-300">未检测到（不影响内置模拟/仿真模式）</span>
                      )}
                    </div>
                  </div>
                </SettingRow>
              )
            })}
          </div>
        </div>
      )}
    </div>
  )
}
