import React, { useState } from 'react'
import {
  AlertTriangle, CheckCircle2, ClipboardList, Code2, Cpu,
  ExternalLink, GitBranch, Layers, Loader2, Rocket, Search, Table2,
} from 'lucide-react'
import { archApi, simEdaApi } from '../api/client'
import { StagedPatch } from '../types'
import { ArchBomTablePane } from './arch/ArchBomTablePane'
import { ArchLcscLiveSearchPane } from './arch/ArchLcscLiveSearchPane'
import { ARCH_PRESETS, ArchPreset, ArchPromptChatPane, RefineMessage } from './arch/ArchPromptChatPane'
import { ArchTopologyAndPinmuxPane } from './arch/ArchTopologyAndPinmuxPane'

interface Props {
  onCommitted: (result: { bom_path: string; spec_path: string; patch: StagedPatch }) => void
  onNotify: (msg: string) => void
}

function nowTime() {
  const d = new Date()
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

export const RequirementWorkbenchPane: React.FC<Props> = ({ onCommitted, onNotify }) => {
  const [reqText, setReqText] = useState(ARCH_PRESETS[0].text)
  const [voltage, setVoltage] = useState(ARCH_PRESETS[0].voltage)
  const [layers, setLayers] = useState(ARCH_PRESETS[0].layers)
  const [stackupId, setStackupId] = useState(ARCH_PRESETS[0].stackupId)
  const [interfaces, setInterfaces] = useState<string[]>(ARCH_PRESETS[0].interfaces)
  const [features, setFeatures] = useState<string[]>(ARCH_PRESETS[0].features)
  const [strategy, setStrategy] = useState<'basic_first' | 'performance' | 'compact'>(ARCH_PRESETS[0].strategy)
  const [useLlm, setUseLlm] = useState(true)

  const [spec, setSpec] = useState<any | null>(null)
  const [history, setHistory] = useState<any[]>([])
  const [messages, setMessages] = useState<RefineMessage[]>([])
  const [subTab, setSubTab] = useState<'bom' | 'lcsc_live' | 'topology' | 'pinmux' | 'header'>('bom')
  const [targetSlotId, setTargetSlotId] = useState('')
  const [searchSeed, setSearchSeed] = useState<string | undefined>(undefined)
  const [busy, setBusy] = useState(false)
  const [refining, setRefining] = useState(false)
  const [committing, setCommitting] = useState(false)
  const [pushingEda, setPushingEda] = useState<string | null>(null)

  const pushHistory = (prev: any | null) => {
    if (prev) setHistory((h) => [...h.slice(-14), prev])
  }

  const runDecompose = async (override?: ArchPreset) => {
    setBusy(true)
    try {
      const res = await archApi.decompose(override?.text ?? reqText, {
        voltage: override?.voltage ?? voltage,
        layers: override?.layers ?? layers,
        stackup_id: override?.stackupId ?? stackupId,
        interfaces: override?.interfaces ?? interfaces,
        features: override?.features ?? features,
        strategy: override?.strategy ?? strategy,
      })
      if (res?.ok) {
        pushHistory(spec)
        setSpec(res)
        setSubTab('bom')
        setMessages((m) => [
          ...m,
          { role: 'assistant', text: `已完成「${res.project_title}」拆解：${res.summary?.total_unique_parts} 类器件，基础库 ${res.summary?.basic_lib_ratio_pct}%，引脚冲突 ${res.pin_audit?.conflict_count ?? 0} 处。`, ts: nowTime() },
        ])
      } else {
        onNotify(res?.error || '需求拆解失败')
      }
    } catch (e: any) {
      onNotify(e?.message || String(e))
    } finally {
      setBusy(false)
    }
  }

  const applyPreset = (p: ArchPreset) => {
    setReqText(p.text)
    setVoltage(p.voltage)
    setLayers(p.layers)
    setStackupId(p.stackupId)
    setInterfaces(p.interfaces)
    setFeatures(p.features)
    setStrategy(p.strategy)
    runDecompose(p)
  }

  const handleSpecChange = async (nextSpec: any, revalidate = false) => {
    setSpec(nextSpec)
    if (!revalidate) return
    const res = await archApi.validate(nextSpec).catch(() => null)
    if (res?.ok && res.spec) setSpec(res.spec)
  }

  const handleRevalidate = async () => {
    if (!spec) return
    const res = await archApi.validate(spec).catch(() => null)
    if (res?.ok && res.spec) {
      setSpec(res.spec)
      const c = res.pin_audit?.conflict_count ?? 0
      onNotify(c === 0 ? '引脚核验通过：0 处冲突 ✓' : `警告：检测到 ${c} 处引脚冲突！`)
    }
  }

  const handleRefine = async (instruction: string) => {
    if (!spec || refining) return
    setRefining(true)
    setMessages((m) => [...m, { role: 'user', text: instruction, ts: nowTime() }])
    try {
      const res = await archApi.refine(spec, instruction, useLlm)
      if (res?.ok && res.spec) {
        pushHistory(spec)
        setSpec(res.spec)
        setMessages((m) => [...m, { role: 'assistant', text: res.summary_text || '方案已更新', llmUsed: res.llm_used, ts: nowTime() }])
      } else {
        onNotify(res?.error || '迭代优化失败')
      }
    } catch (e: any) {
      onNotify(e?.message || String(e))
    } finally {
      setRefining(false)
    }
  }

  const handleUndo = () => {
    if (!history.length) return
    const prev = history[history.length - 1]
    setHistory((h) => h.slice(0, -1))
    setSpec(prev)
    onNotify('已撤销上一轮方案改动')
  }

  const handleOpenLiveSearch = (slotId: string, seedQuery?: string) => {
    setTargetSlotId(slotId)
    setSearchSeed(seedQuery || undefined)
    setSubTab('lcsc_live')
  }

  const handleSelectLivePart = async (part: any, mode: 'add' | 'replace' | 'alt') => {
    if (!spec) return
    pushHistory(spec)
    const slots: any[] = spec.bom_slots || []
    let nextSlots = slots
    if (mode === 'add' || !targetSlotId) {
      const nextSlot = {
        slot_id: `live_${part.lcsc.toLowerCase()}_${Date.now().toString(36)}`,
        role: part.category || '立创实时器件',
        designator: `U${slots.length + 1}`,
        qty: 1,
        selected_lcsc: part.lcsc,
        reason: part.summary || '来自立创商城实时搜索',
        candidates: [part],
      }
      nextSlots = [...slots, nextSlot]
      onNotify(`已加入 ${part.mpn} (${part.lcsc}, 库存 ${part.stock ?? 0})`)
    } else {
      nextSlots = slots.map((s) => {
        if (s.slot_id !== targetSlotId) return s
        const cands = [...(s.candidates || [])]
        const idx = cands.findIndex((c: any) => c.lcsc === part.lcsc)
        if (idx >= 0) cands[idx] = { ...cands[idx], ...part }
        else cands.unshift(part)
        return { ...s, candidates: cands, selected_lcsc: mode === 'replace' ? part.lcsc : s.selected_lcsc }
      })
      onNotify(mode === 'replace' ? `已将目标槽位替换为 ${part.mpn} (${part.lcsc})` : `已将 ${part.mpn} 加入备选列表`)
    }
    await handleSpecChange({ ...spec, bom_slots: nextSlots }, true)
    if (mode === 'replace') setSubTab('bom')
  }

  const handleCommit = async () => {
    if (!spec || committing) return
    setCommitting(true)
    try {
      const res = await archApi.commit(spec)
      if (res?.ok) {
        if (res.hardware_spec) setSpec(res.hardware_spec)
        onCommitted({ bom_path: res.bom_path, spec_path: res.spec_path, patch: res.patch })
      } else {
        onNotify(res?.error || '导出失败')
      }
    } finally {
      setCommitting(false)
    }
  }

  const handlePushEda = async (target: 'jlceda' | 'altium') => {
    setPushingEda(target)
    try {
      const action = target === 'jlceda' ? 'push_bom' : 'apply_stackup_rules'
      const res = await simEdaApi.callBridge({ target, action, execute_live: false })
      if (res?.ok) {
        onNotify(target === 'jlceda' ? (res.live_connected ? '已实时推送 BOM 至嘉立创 EDA Pro ✓' : '嘉立创插件未连接，已生成离线推送载荷') : `已生成 Altium 规则脚本：${res.script_path || 'ok'}`)
      } else {
        onNotify(res?.error || `调用 ${target} 桥接失败`)
      }
    } finally {
      setPushingEda(null)
    }
  }

  const summary = spec?.summary || {}
  const pinAudit = spec?.pin_audit || { conflict_count: 0, used_pin_count: 0, total_gpio: 38 }
  const conflicts = Number(pinAudit.conflict_count || 0)

  return (
    <div className="h-full w-full flex flex-col bg-[#181818] text-[#cccccc] min-h-0">
      <div className="h-10 px-3 bg-[#202024] border-b border-[#333337] flex items-center justify-between gap-3 shrink-0">
        <div className="flex items-center gap-2 min-w-0">
          <ClipboardList size={15} className="text-[#4fc1ff] shrink-0" />
          <span className="font-semibold text-[12.5px] text-white truncate">
            需求拆解与立创元器件选型工作台 v2.0
            {spec?.project_title ? <span className="text-[#9cdcfe] font-normal ml-2">— {spec.project_title}</span> : null}
          </span>
        </div>
        <div className="flex items-center gap-2 text-[10.5px] text-[#999] shrink-0">
          <span>直连立创商城/嘉立创SMT实时API</span>
          <span>·</span>
          <span>实时引脚冲突审计</span>
          <span>·</span>
          <span>可编译 HAL 头文件</span>
        </div>
      </div>

      <div className="flex-1 flex min-h-0 overflow-hidden">
        <ArchPromptChatPane
          reqText={reqText}
          voltage={voltage}
          stackupId={stackupId}
          interfaces={interfaces}
          features={features}
          strategy={strategy}
          useLlm={useLlm}
          busy={busy}
          refining={refining}
          hasSpec={Boolean(spec)}
          messages={messages}
          canUndo={history.length > 0}
          onReqTextChange={setReqText}
          onVoltageChange={setVoltage}
          onStackupChange={(id, l) => { setStackupId(id); setLayers(l) }}
          onToggleIface={(name) => setInterfaces((prev) => (prev.includes(name) ? prev.filter((x) => x !== name) : [...prev, name]))}
          onToggleFeature={(id) => setFeatures((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]))}
          onStrategyChange={setStrategy}
          onUseLlmChange={setUseLlm}
          onApplyPreset={applyPreset}
          onDecompose={() => runDecompose()}
          onRefine={handleRefine}
          onUndo={handleUndo}
        />

        <div className="flex-1 flex flex-col min-w-0 min-h-0">
          {!spec ? (
            <div className="flex-1 flex flex-col items-center justify-center p-8 text-center space-y-4">
              <ClipboardList size={42} className="text-[#007acc]/70" />
              <div className="text-sm text-[#e6e6e6] font-semibold">选择左侧场景模板，或输入一句话需求开始拆解</div>
              <div className="text-xs text-[#888] max-w-md leading-relaxed">
                工作台将自动生成：① 真实立创 C 编号 BOM（含基础库/扩展库换料费测算）、② 离线 SVG 系统拓扑与电源树、③ 严格无冲突的 STM32 引脚规划与可编译 <code className="text-[#9cdcfe]">board_pinmux.h</code>。
              </div>
              <button onClick={() => runDecompose()} disabled={busy} className="px-4 py-2 rounded bg-[#007acc] hover:bg-[#1a8cd8] text-white text-xs font-medium flex items-center gap-1.5">
                {busy ? <Loader2 size={14} className="animate-spin" /> : <Rocket size={14} />}
                立即用「{ARCH_PRESETS[0].label}」体验拆解
              </button>
            </div>
          ) : (
            <>
              <div className="grid grid-cols-5 gap-2 p-2.5 bg-[#1c1c20] border-b border-[#333337] shrink-0">
                <div className="p-2 rounded bg-[#232328] border border-[#32323a]">
                  <div className="text-[10px] text-[#888]">器件种类 / 贴片数</div>
                  <div className="text-[13px] font-semibold text-white font-mono">{summary.total_unique_parts ?? 0} 类 / {summary.total_placements ?? 0} 点</div>
                </div>
                <div className="p-2 rounded bg-[#232328] border border-[#32323a]">
                  <div className="text-[10px] text-[#888]">嘉立创基础库占比</div>
                  <div className="text-[13px] font-semibold text-emerald-300 font-mono">{summary.basic_lib_ratio_pct ?? 0}% ({summary.basic_lib_count ?? 0}/{summary.total_unique_parts ?? 0})</div>
                </div>
                <div className="p-2 rounded bg-[#232328] border border-[#32323a]">
                  <div className="text-[10px] text-[#888]">预估 BOM + 换料费</div>
                  <div className="text-[13px] font-semibold text-[#e2c08d] font-mono">¥{Number(summary.estimated_bom_cny || 0).toFixed(1)} + ¥{Number(summary.estimated_jlc_feeder_fee_cny || 0).toFixed(0)}</div>
                </div>
                <div className={`p-2 rounded border ${conflicts ? 'bg-rose-950/50 border-rose-700' : 'bg-[#232328] border-[#32323a]'}`}>
                  <div className="text-[10px] text-[#888]">引脚冲突审计</div>
                  <div className={`text-[13px] font-semibold font-mono flex items-center gap-1 ${conflicts ? 'text-rose-300' : 'text-emerald-300'}`}>
                    {conflicts ? <AlertTriangle size={13} /> : <CheckCircle2 size={13} />}
                    {conflicts ? `${conflicts} 处冲突` : `0 冲突 (${pinAudit.used_pin_count || 0}脚)`}
                  </div>
                </div>
                <div className="p-2 rounded bg-[#232328] border border-[#32323a]">
                  <div className="text-[10px] text-[#888]">推荐 PCB 叠层</div>
                  <div className="text-[12px] font-semibold text-[#9cdcfe] font-mono truncate">{spec.layers}L · {spec.stackup_id}</div>
                </div>
              </div>

              <div className="h-8 px-2 bg-[#252528] border-b border-[#333337] flex items-center gap-1 text-[11px] shrink-0 overflow-x-auto">
                <button onClick={() => setSubTab('bom')} className={`h-full px-3 flex items-center gap-1.5 border-b-2 shrink-0 ${subTab === 'bom' ? 'border-[#007acc] text-white' : 'border-transparent text-[#999] hover:text-[#ddd]'}`}><Table2 size={12} /> BOM 表 ({(spec.bom_slots || []).length})</button>
                <button onClick={() => setSubTab('lcsc_live')} className={`h-full px-3 flex items-center gap-1.5 border-b-2 shrink-0 ${subTab === 'lcsc_live' ? 'border-[#007acc] text-[#4fc1ff]' : 'border-transparent text-[#999] hover:text-[#ddd]'}`}><Search size={12} /> 立创商城实时搜料</button>
                <button onClick={() => setSubTab('topology')} className={`h-full px-3 flex items-center gap-1.5 border-b-2 shrink-0 ${subTab === 'topology' ? 'border-[#007acc] text-white' : 'border-transparent text-[#999] hover:text-[#ddd]'}`}><GitBranch size={12} /> 拓扑框图 / 电源树 / DFM</button>
                <button onClick={() => setSubTab('pinmux')} className={`h-full px-3 flex items-center gap-1.5 border-b-2 shrink-0 ${subTab === 'pinmux' ? 'border-[#007acc] text-white' : 'border-transparent text-[#999] hover:text-[#ddd]'}`}><Cpu size={12} /> 引脚规划 {conflicts ? <span className="px-1 rounded bg-rose-700 text-white text-[9.5px]">{conflicts}</span> : null}</button>
                <button onClick={() => setSubTab('header')} className={`h-full px-3 flex items-center gap-1.5 border-b-2 shrink-0 ${subTab === 'header' ? 'border-[#007acc] text-white' : 'border-transparent text-[#999] hover:text-[#ddd]'}`}><Code2 size={12} /> board_pinmux.h</button>
              </div>

              <div className="flex-1 min-h-0 overflow-hidden">
                {subTab === 'bom' && <ArchBomTablePane spec={spec} onChangeSpec={handleSpecChange} onOpenLiveSearch={handleOpenLiveSearch} onNotify={onNotify} />}
                {subTab === 'lcsc_live' && <ArchLcscLiveSearchPane spec={spec} targetSlotId={targetSlotId} initialQuery={searchSeed} onTargetSlotChange={setTargetSlotId} onSelectPart={handleSelectLivePart} onNotify={onNotify} />}
                {(subTab === 'topology' || subTab === 'pinmux' || subTab === 'header') && <ArchTopologyAndPinmuxPane mode={subTab} spec={spec} onChangeSpec={handleSpecChange} onRevalidate={handleRevalidate} onNotify={onNotify} />}
              </div>

              <div className="px-3 py-2 bg-[#202024] border-t border-[#333337] flex flex-wrap items-center justify-between gap-2 text-[11px] shrink-0">
                <div className="flex items-center gap-2">
                  <button onClick={() => handlePushEda('jlceda')} disabled={pushingEda !== null} className="px-2.5 py-1 rounded bg-[#2d2d34] hover:bg-[#3b3b44] border border-[#45454f] text-[#ddd] flex items-center gap-1">
                    {pushingEda === 'jlceda' ? <Loader2 size={12} className="animate-spin" /> : <ExternalLink size={12} className="text-[#4fc1ff]" />}
                    推送 BOM 至嘉立创 EDA Pro
                  </button>
                  <button onClick={() => handlePushEda('altium')} disabled={pushingEda !== null} className="px-2.5 py-1 rounded bg-[#2d2d34] hover:bg-[#3b3b44] border border-[#45454f] text-[#ddd] flex items-center gap-1">
                    {pushingEda === 'altium' ? <Loader2 size={12} className="animate-spin" /> : <Layers size={12} className="text-amber-300" />}
                    生成 Altium 规则脚本 (.pas)
                  </button>
                </div>

                <button onClick={handleCommit} disabled={committing} className="px-3.5 py-1.5 rounded bg-emerald-700 hover:bg-emerald-600 disabled:opacity-50 text-white font-medium flex items-center gap-1.5">
                  {committing ? <Loader2 size={13} className="animate-spin" /> : <Rocket size={13} />}
                  确认定型：导出 BOM_JLCPCB_SMT.csv + 提交 board_pinmux.h Diff
                </button>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
