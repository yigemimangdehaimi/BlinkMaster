import React, { useEffect, useState } from 'react'
import { Bot, CheckCircle2, ChevronDown, ChevronRight, Loader2, Lock, XCircle, Zap } from 'lucide-react'
import { settingsApi } from '../../api/client'
import { AppSettings, SquadRole } from '../../types'
import { RELAY_PRESETS, SETTINGS_INPUT_CLS, SettingRow } from './SettingWidgets'

interface Props {
  settings: AppSettings
  defaults: AppSettings
  squadCfg: any
  isSearching: boolean
  showRow: (sec: 'ai_models', text: string, modified: boolean) => boolean
  saveField: (patch: any) => Promise<void>
  resetOne: (dotted: string) => Promise<void>
  onSaveSquad: (squadPayload: any) => Promise<void>
  onNotify: (msg: string) => void
}

export const AiModelsSection: React.FC<Props> = ({
  settings, defaults, squadCfg, isSearching, showRow, saveField, resetOne, onSaveSquad, onNotify,
}) => {
  const [baseUrl, setBaseUrl] = useState(squadCfg?.base_url || 'https://rivernexus.vip/v1')
  const [apiKeyInput, setApiKeyInput] = useState('')
  const [roleDrafts, setRoleDrafts] = useState<SquadRole[]>([])
  const [roleKeys, setRoleKeys] = useState<Record<string, string>>({})
  const [expandedRole, setExpandedRole] = useState<Record<string, boolean>>({})
  const [testingConn, setTestingConn] = useState(false)
  const [connResult, setConnResult] = useState<{ ok: boolean; latency_ms?: number; models: string[]; error?: string } | null>(null)

  useEffect(() => {
    if (!squadCfg) return
    if (squadCfg.base_url) setBaseUrl(squadCfg.base_url)
    if (Array.isArray(squadCfg.roles)) {
      setRoleDrafts(squadCfg.roles.map((r: SquadRole) => ({ ...r })))
    }
  }, [squadCfg])

  const secretLabel =
    squadCfg?.secret_backend === 'wincred'
      ? 'Windows 凭据管理器'
      : squadCfg?.secret_backend === 'dpapi'
      ? 'Windows DPAPI 加密库'
      : '尚未保存密钥'

  const saveSquad = async (extra?: { clear_api_key?: boolean; reset_roles?: boolean }) => {
    const rolesPayload = roleDrafts.map((r) => ({
      id: r.id,
      name: r.name,
      model: r.model,
      base_url: r.base_url || '',
      ...(roleKeys[r.id] ? { api_key: roleKeys[r.id] } : {}),
    }))
    await onSaveSquad({
      base_url: baseUrl,
      ...(apiKeyInput.trim() ? { api_key: apiKeyInput.trim() } : {}),
      ...(extra?.clear_api_key ? { clear_api_key: true } : {}),
      ...(extra?.reset_roles ? { reset_roles: true } : { roles: rolesPayload }),
    })
    setApiKeyInput('')
    setRoleKeys({})
    onNotify('AI 战队中转站与加密凭据已保存')
  }

  const testConnection = async () => {
    setTestingConn(true)
    setConnResult(null)
    try {
      const res = await settingsApi.testAiConnection(baseUrl, apiKeyInput.trim())
      setConnResult({ ok: Boolean(res.ok), latency_ms: res.latency_ms, models: res.models || [], error: res.error })
      onNotify(res.ok ? `中转站连接成功 (${res.latency_ms}ms)，发现 ${res.count || 0} 个可用模型` : `连接失败：${res.error || '未知错误'}`)
    } catch (err: any) {
      setConnResult({ ok: false, models: [], error: String(err?.message || err) })
    } finally {
      setTestingConn(false)
    }
  }

  const discoveredModels = connResult?.models || []

  return (
    <>
      <datalist id="bm-discovered-models">
        {discoveredModels.map((m) => <option key={m} value={m} />)}
      </datalist>

      {!isSearching && (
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
              <input value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} placeholder="https://rivernexus.vip/v1" className={`w-full font-mono ${SETTINGS_INPUT_CLS}`} />
            </div>
            <div className="space-y-1">
              <label className="text-[11px] text-[#b4b8c2]">
                全局 API Key {squadCfg?.api_key_configured ? `(已保存 ${squadCfg.api_key_masked})` : '(未配置时自动降级为零 Key 本地闭环)'}
              </label>
              <div className="flex gap-1.5">
                <input type="password" value={apiKeyInput} onChange={(e) => setApiKeyInput(e.target.value)} placeholder={squadCfg?.api_key_configured ? '留空保持原密钥，或输入新密钥覆盖' : 'sk-...'} className={`flex-1 font-mono ${SETTINGS_INPUT_CLS}`} />
                {squadCfg?.api_key_configured && (
                  <button onClick={() => saveSquad({ clear_api_key: true })} className="px-2.5 rounded bg-rose-900/70 hover:bg-rose-800 text-rose-100 text-[11px] shrink-0">
                    清除
                  </button>
                )}
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2 flex-wrap">
            <button onClick={() => saveSquad()} className="px-3.5 py-1.5 rounded bg-[#007acc] hover:bg-[#1a8cd8] text-white text-[11.5px] font-medium">
              保存中转站与五角色配置
            </button>
            <button onClick={testConnection} disabled={testingConn} className="px-3 py-1.5 rounded bg-[#2c313c] hover:bg-[#383e4c] border border-[#454b5a] text-[#ffd23f] text-[11.5px] flex items-center gap-1.5 disabled:opacity-60">
              {testingConn ? <Loader2 size={13} className="animate-spin" /> : <Zap size={13} />}
              测试连接并拉取模型列表
            </button>
            <button onClick={() => saveSquad({ reset_roles: true })} className="ml-auto text-[11px] text-[#7ec4ff] hover:underline">
              恢复五角色默认模型
            </button>
          </div>

          {connResult && (
            <div className={`p-2.5 rounded text-[11px] border ${connResult.ok ? 'bg-emerald-950/35 border-emerald-700/45 text-emerald-200' : 'bg-rose-950/35 border-rose-700/45 text-rose-200'}`}>
              <div className="flex items-center gap-1.5 font-medium">
                {connResult.ok ? <CheckCircle2 size={13} /> : <XCircle size={13} />}
                {connResult.ok ? `连接成功 · 延迟 ${connResult.latency_ms}ms · 发现 ${connResult.models.length} 个模型` : `连接失败 · ${connResult.error}`}
              </div>
              {connResult.models.length > 0 && (
                <div className="mt-1.5 flex flex-wrap gap-1 max-h-20 overflow-y-auto">
                  {connResult.models.slice(0, 24).map((m) => (
                    <span key={m} className="px-1.5 py-0.5 rounded bg-[#141416] text-[#9cdcfe] font-mono text-[10px]">{m}</span>
                  ))}
                </div>
              )}
            </div>
          )}

          <div className="pt-2 border-t border-[#343740] space-y-2">
            <div className="text-[11.5px] font-semibold text-[#e6e6e6]">五角色独立模型与专属提示词路由</div>
            <div className="space-y-1.5">
              {roleDrafts.map((rd, idx) => {
                const isExp = Boolean(expandedRole[rd.id])
                return (
                  <div key={rd.id} className="rounded bg-[#1a1c20] border border-[#30333b] overflow-hidden">
                    <div className="px-2.5 py-2 flex items-center gap-2.5 flex-wrap">
                      <button onClick={() => setExpandedRole((p) => ({ ...p, [rd.id]: !p[rd.id] }))} className="text-[#888] hover:text-white">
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
                        className={`flex-1 min-w-[180px] font-mono py-1 ${SETTINGS_INPUT_CLS}`}
                      />
                    </div>
                    {isExp && (
                      <div className="px-3 pb-3 pt-1 border-t border-[#282b33] space-y-2 bg-[#16171a]">
                        <div className="text-[10.5px] text-[#8f94a0]">专长：{rd.specialty}</div>
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                          <input value={rd.base_url || ''} onChange={(e) => { const val = e.target.value; setRoleDrafts((prev) => prev.map((it, i) => (i === idx ? { ...it, base_url: val } : it))) }} placeholder="可选：该角色专属 Base URL（留空复用全局）" className={`w-full font-mono text-[11px] ${SETTINGS_INPUT_CLS}`} />
                          <input type="password" value={roleKeys[rd.id] || ''} onChange={(e) => setRoleKeys((prev) => ({ ...prev, [rd.id]: e.target.value }))} placeholder="可选：该角色专属 API Key（加密保存）" className={`w-full font-mono text-[11px] ${SETTINGS_INPUT_CLS}`} />
                        </div>
                        <div>
                          <div className="text-[10.5px] text-[#aaa] mb-1">角色附加 System Prompt</div>
                          <textarea rows={2} value={settings.ai.rolePrompts[rd.id] || ''} onChange={(e) => saveField({ ai: { rolePrompts: { ...settings.ai.rolePrompts, [rd.id]: e.target.value } } })} placeholder={`例如：作为${rd.name}，输出时优先给出寄存器地址与位域掩码…`} className={`w-full text-[11px] ${SETTINGS_INPUT_CLS}`} />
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

      {showRow('ai_models', 'ai.temperature 采样温度 temperature', settings.ai.temperature !== defaults.ai.temperature) && (
        <SettingRow sectionLabel="AI" title="采样温度 (Temperature)" keyPath="ai.temperature" description="控制模型输出随机性；嵌入式代码与寄存器排查推荐 0.1–0.3。" modified={settings.ai.temperature !== defaults.ai.temperature} onReset={() => resetOne('ai.temperature')}>
          <div className="flex items-center gap-3">
            <input type="range" min={0} max={1.5} step={0.05} value={settings.ai.temperature} onChange={(e) => saveField({ ai: { temperature: Number(e.target.value) } })} className="w-56 accent-[#007acc]" />
            <span className="font-mono text-[12px] text-[#7ec4ff] w-10">{settings.ai.temperature.toFixed(2)}</span>
          </div>
        </SettingRow>
      )}
      {showRow('ai_models', 'ai.maxTokens 最大输出长度 max tokens', settings.ai.maxTokens !== defaults.ai.maxTokens) && (
        <SettingRow sectionLabel="AI" title="单轮最大输出 Tokens" keyPath="ai.maxTokens" description="限制外部 LLM 单次回复的最大 Token 长度（256–16384）。" modified={settings.ai.maxTokens !== defaults.ai.maxTokens} onReset={() => resetOne('ai.maxTokens')}>
          <input type="number" min={256} max={16384} step={256} value={settings.ai.maxTokens} onChange={(e) => saveField({ ai: { maxTokens: Number(e.target.value) } })} className={`w-36 font-mono ${SETTINGS_INPUT_CLS}`} />
        </SettingRow>
      )}
      {showRow('ai_models', 'ai.maxToolRounds 工具调用最大轮数 tool rounds', settings.ai.maxToolRounds !== defaults.ai.maxToolRounds) && (
        <SettingRow sectionLabel="AI" title="最大 Tool-Calling 循环轮数" keyPath="ai.maxToolRounds" description="允许 AI 在单次对话中连续调用工具的最大轮数（1–12）。" modified={settings.ai.maxToolRounds !== defaults.ai.maxToolRounds} onReset={() => resetOne('ai.maxToolRounds')}>
          <input type="number" min={1} max={12} value={settings.ai.maxToolRounds} onChange={(e) => saveField({ ai: { maxToolRounds: Number(e.target.value) } })} className={`w-28 font-mono ${SETTINGS_INPUT_CLS}`} />
        </SettingRow>
      )}
      {showRow('ai_models', 'ai.enableThinkingStream 思考过程流式 reasoning', settings.ai.enableThinkingStream !== defaults.ai.enableThinkingStream) && (
        <SettingRow sectionLabel="AI" title="显示思考过程流 (Reasoning Stream)" keyPath="ai.enableThinkingStream" description="在右侧驾驶舱折叠卡片中实时展示模型的 reasoning_content 思考链。" modified={settings.ai.enableThinkingStream !== defaults.ai.enableThinkingStream} onReset={() => resetOne('ai.enableThinkingStream')}>
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input type="checkbox" checked={settings.ai.enableThinkingStream} onChange={(e) => saveField({ ai: { enableThinkingStream: e.target.checked } })} className="accent-[#007acc]" />
            <span className="text-[12px]">启用思考过程流式回显</span>
          </label>
        </SettingRow>
      )}
      {showRow('ai_models', 'ai.enableVisionMultimodal 多模态审图 vision image png', settings.ai.enableVisionMultimodal !== defaults.ai.enableVisionMultimodal) && (
        <SettingRow sectionLabel="AI" title="启用多模态波形审图 (Vision)" keyPath="ai.enableVisionMultimodal" description="使用【审图 Vision】角色时自动附带 SciPy 诊断 PNG 图片；不支持时自动降级为文本 KPI。" modified={settings.ai.enableVisionMultimodal !== defaults.ai.enableVisionMultimodal} onReset={() => resetOne('ai.enableVisionMultimodal')}>
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input type="checkbox" checked={settings.ai.enableVisionMultimodal} onChange={(e) => saveField({ ai: { enableVisionMultimodal: e.target.checked } })} className="accent-[#007acc]" />
            <span className="text-[12px]">允许发送波形 PNG 给 Vision 角色</span>
          </label>
        </SettingRow>
      )}
      {showRow('ai_models', 'ai.globalSystemPrompt 全局提示词 system prompt', settings.ai.globalSystemPrompt !== defaults.ai.globalSystemPrompt) && (
        <SettingRow sectionLabel="AI" title="全局附加 System Prompt" keyPath="ai.globalSystemPrompt" description="会追加注入到所有 5 个 AI 角色的系统提示词中。" modified={settings.ai.globalSystemPrompt !== defaults.ai.globalSystemPrompt} onReset={() => resetOne('ai.globalSystemPrompt')}>
          <textarea rows={3} value={settings.ai.globalSystemPrompt} onChange={(e) => saveField({ ai: { globalSystemPrompt: e.target.value } })} placeholder="例如：所有 C 代码注释使用中文，禁用动态 malloc，PWM 死区默认保留 ≥ 800ns…" className={`w-full max-w-2xl text-[11.5px] ${SETTINGS_INPUT_CLS}`} />
        </SettingRow>
      )}
    </>
  )
}
