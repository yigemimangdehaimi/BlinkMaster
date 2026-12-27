import React, { useState } from 'react'
import { BookOpen, Check, Copy, PlugZap, Plus, ShieldCheck, Trash2 } from 'lucide-react'
import { settingsApi } from '../../api/client'
import { AppSettings, SkillDetailItem } from '../../types'
import { SETTINGS_INPUT_CLS, SettingRow } from './SettingWidgets'

interface Props {
  settings: AppSettings
  defaults: AppSettings
  skills: SkillDetailItem[]
  aiToolsData: any
  isSearching: boolean
  showRow: (sec: 'ai_skills_mcp', text: string, modified: boolean) => boolean
  saveField: (patch: any) => Promise<void>
  resetOne: (dotted: string) => Promise<void>
  onSkillsUpdated: (next: SkillDetailItem[]) => void
  onNotify: (msg: string) => void
}

export const AiSkillsMcpSection: React.FC<Props> = ({
  settings, defaults, skills, aiToolsData, isSearching, showRow, saveField, resetOne, onSkillsUpdated, onNotify,
}) => {
  const [skillPreview, setSkillPreview] = useState<string | null>(null)
  const [newSkillOpen, setNewSkillOpen] = useState(false)
  const [skSlug, setSkSlug] = useState('')
  const [skName, setSkName] = useState('')
  const [skDesc, setSkDesc] = useState('')
  const [skBody, setSkBody] = useState('')
  const [mcpCopyMode, setMcpCopyMode] = useState<'http' | 'stdio' | null>(null)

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
    const res = await settingsApi.manageSkill({
      action: 'save',
      slug: skSlug.trim(),
      name: skName.trim() || skSlug.trim(),
      description: skDesc.trim(),
      body: skBody,
      always_apply: true,
    })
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
    const res = await settingsApi.manageSkill({ action: 'delete', slug })
    if (res.ok) {
      onSkillsUpdated(res.skills || [])
      onNotify(`已删除自定义技能 ${slug}`)
    }
  }

  const copyMcpCfg = (mode: 'http' | 'stdio') => {
    const obj = mode === 'http' ? aiToolsData?.mcp_config : aiToolsData?.mcp_stdio_config
    navigator.clipboard?.writeText(JSON.stringify(obj || {}, null, 2))
    setMcpCopyMode(mode)
    setTimeout(() => setMcpCopyMode(null), 1600)
    onNotify(`已复制 ${mode.toUpperCase()} MCP 配置`)
  }

  return (
    <>
      {showRow('ai_skills_mcp', 'serial.autoExperimentAllowed 安全护栏 AI 自动激励', settings.serial.autoExperimentAllowed !== defaults.serial.autoExperimentAllowed) && (
        <SettingRow sectionLabel="AI Safety" title="允许 AI 自动下发串口激励指令" keyPath="serial.autoExperimentAllowed" description="关闭后，AI 只能执行只读抓数与源码分析，严禁自动发送 step/pid 等激励命令。" modified={settings.serial.autoExperimentAllowed !== defaults.serial.autoExperimentAllowed} onReset={() => resetOne('serial.autoExperimentAllowed')}>
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input type="checkbox" checked={settings.serial.autoExperimentAllowed} onChange={(e) => saveField({ serial: { autoExperimentAllowed: e.target.checked } })} className="accent-[#007acc]" />
            <ShieldCheck size={14} className={settings.serial.autoExperimentAllowed ? 'text-emerald-400' : 'text-[#777]'} />
            <span className="text-[12px]">授权 AI 闭环实验写入（急停按钮随时最高优先阻断）</span>
          </label>
        </SettingRow>
      )}
      {showRow('ai_skills_mcp', 'ai.autoInjectSkills 技能注入 skill markdown', settings.ai.autoInjectSkills !== defaults.ai.autoInjectSkills) && (
        <SettingRow sectionLabel="AI Skills" title="自动按需注入 SKILL.md 领域规范" keyPath="ai.autoInjectSkills" description="根据用户提问和当前角色，自动将启用的内置/自定义 SKILL.md 规范注入上下文。" modified={settings.ai.autoInjectSkills !== defaults.ai.autoInjectSkills} onReset={() => resetOne('ai.autoInjectSkills')}>
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input type="checkbox" checked={settings.ai.autoInjectSkills} onChange={(e) => saveField({ ai: { autoInjectSkills: e.target.checked } })} className="accent-[#007acc]" />
            <span className="text-[12px]">启用自动技能注入</span>
          </label>
        </SettingRow>
      )}

      {!isSearching && (
        <>
          <div className="p-4 rounded-md bg-[#23252a] border border-[#353840] space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div className="text-[13px] font-semibold text-white flex items-center gap-1.5">
                <BookOpen size={14} className="text-purple-300" /> 技能库管理 (内置 + 用户自定义 SKILL.md)
              </div>
              <button onClick={() => setNewSkillOpen((v) => !v)} className="px-2.5 py-1 rounded bg-[#007acc] hover:bg-[#1a8cd8] text-white text-[11px] flex items-center gap-1">
                <Plus size={12} /> 新建自定义技能
              </button>
            </div>
            {newSkillOpen && (
              <div className="p-3 rounded bg-[#16171a] border border-[#3a3d46] space-y-2">
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                  <input value={skSlug} onChange={(e) => setSkSlug(e.target.value)} placeholder="标识 slug (如 my-foc-rules)" className={`font-mono ${SETTINGS_INPUT_CLS}`} />
                  <input value={skName} onChange={(e) => setSkName(e.target.value)} placeholder="技能名称（如 公司 FOC 编码规范）" className={SETTINGS_INPUT_CLS} />
                </div>
                <input value={skDesc} onChange={(e) => setSkDesc(e.target.value)} placeholder="一句话描述该技能的适用场景" className={`w-full ${SETTINGS_INPUT_CLS}`} />
                <textarea rows={4} value={skBody} onChange={(e) => setSkBody(e.target.value)} placeholder="填写 Markdown 正文规则…" className={`w-full font-mono text-[11.5px] ${SETTINGS_INPUT_CLS}`} />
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
                      <input type="checkbox" checked={sk.enabled} onChange={() => toggleSkillEnabled(sk)} className="accent-[#007acc]" />
                      <span className="font-semibold text-[12px] text-[#eee] truncate">{sk.name}</span>
                      <span className={`text-[9.5px] px-1.5 rounded ${sk.source === 'user' ? 'bg-purple-900/50 text-purple-200' : 'bg-[#2a2d34] text-[#9cdcfe]'}`}>{sk.source === 'user' ? '自定义' : '内置'}</span>
                    </label>
                    <div className="flex items-center gap-1.5 shrink-0">
                      <button onClick={() => setSkillPreview((p) => (p === sk.slug ? null : sk.slug))} className="text-[10.5px] text-[#7ec4ff] hover:underline">{skillPreview === sk.slug ? '收起' : '查看全文'}</button>
                      {sk.source === 'user' && (
                        <button onClick={() => deleteCustomSkill(sk.slug)} className="p-1 rounded hover:bg-rose-900/60 text-rose-300" title="删除自定义技能"><Trash2 size={12} /></button>
                      )}
                    </div>
                  </div>
                  {sk.description && <div className="text-[11px] text-[#9498a2] mt-1 pl-5">{sk.description}</div>}
                  {skillPreview === sk.slug && (
                    <pre className="mt-2 p-2 rounded bg-[#111215] border border-[#262932] text-[10.5px] text-[#b5cea8] whitespace-pre-wrap max-h-48 overflow-y-auto font-mono">{sk.body}</pre>
                  )}
                </div>
              ))}
            </div>
          </div>

          <div className="p-4 rounded-md bg-[#23252a] border border-[#353840] space-y-2.5">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <div className="text-[13px] font-semibold text-white flex items-center gap-1.5"><PlugZap size={14} className="text-emerald-400" /> MCP 开放服务接口（15 工具）</div>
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
              <input type="number" min={1024} max={65535} value={settings.toolchains.mcpPreferredPort} onChange={(e) => saveField({ toolchains: { mcpPreferredPort: Number(e.target.value) } })} className={`w-28 font-mono py-1 ${SETTINGS_INPUT_CLS}`} />
              <span className="text-[10.5px] text-[#888]">（重启点灯大师后生效）</span>
            </div>
          </div>
        </>
      )}
    </>
  )
}
