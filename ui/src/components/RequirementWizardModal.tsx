import React, { useState } from 'react'
import { X, ClipboardList, Sparkles, Rocket, Cpu, Layers, Zap, CheckCircle2, Loader2 } from 'lucide-react'
import { StagedPatch } from '../types'

interface Props {
  open: boolean
  onClose: () => void
  onCommitted: (result: { bom_path: string; spec_path: string; patch: StagedPatch }) => void
}

const PRESETS = [
  {
    label: '24V 15A 无刷 FOC 电调 + CAN',
    text: '设计一块 24V 15A 带 CAN 与 Type-C 串口调试的无刷电机 FOC 驱动板，优先嘉立创 SMT 基础库',
    voltage: '24V',
    layers: 4,
    interfaces: ['CAN', 'USB', 'I2C'],
  },
  {
    label: '工业 RS485/CAN 传感器网关',
    text: '设计一块 12V 供电的工业 RS485 + CAN + I2C 多总线传感器采集网关，带 Type-C 调试口',
    voltage: '12V',
    layers: 4,
    interfaces: ['CAN', 'RS485', 'USB', 'I2C'],
  },
  {
    label: 'Type-C 最小系统控制板',
    text: '设计一块 5V Type-C 供电的 STM32 通用控制开发板，含 I2C 接口与基础库去耦',
    voltage: '5V',
    layers: 2,
    interfaces: ['USB', 'I2C'],
  },
]

export const RequirementWizardModal: React.FC<Props> = ({ open, onClose, onCommitted }) => {
  const [reqText, setReqText] = useState(PRESETS[0].text)
  const [voltage, setVoltage] = useState('24V')
  const [layers, setLayers] = useState<number>(4)
  const [interfaces, setInterfaces] = useState<string[]>(['CAN', 'USB', 'I2C'])
  const [busy, setBusy] = useState(false)
  const [committing, setCommitting] = useState(false)
  const [spec, setSpec] = useState<any | null>(null)
  const [overrides, setOverrides] = useState<Record<string, string>>({})
  const [tab, setTab] = useState<'bom' | 'pinmux' | 'power'>('bom')
  const [errMsg, setErrMsg] = useState<string | null>(null)

  if (!open) return null

  const toggleIface = (name: string) => {
    setInterfaces((prev) => (prev.includes(name) ? prev.filter((x) => x !== name) : [...prev, name]))
  }

  const runDecompose = async (override?: { text: string; voltage: string; layers: number; interfaces: string[] }) => {
    setBusy(true)
    setErrMsg(null)
    try {
      const payload = {
        requirement: override?.text ?? reqText,
        constraints: {
          voltage: override?.voltage ?? voltage,
          layers: override?.layers ?? layers,
          interfaces: override?.interfaces ?? interfaces,
        },
      }
      const res = await fetch('/api/v1/arch/decompose', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      }).then((r) => r.json())
      if (res.ok) {
        setSpec(res)
        setOverrides({})
        setTab('bom')
      } else {
        setErrMsg(res.error || '拆解失败')
      }
    } catch (e: any) {
      setErrMsg(e?.message || String(e))
    } finally {
      setBusy(false)
    }
  }

  const runCommit = async () => {
    if (!spec || committing) return
    setCommitting(true)
    setErrMsg(null)
    try {
      const res = await fetch('/api/v1/arch/commit', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ spec, selected_overrides: overrides }),
      }).then((r) => r.json())
      if (res.ok) {
        onCommitted({ bom_path: res.bom_path, spec_path: res.spec_path, patch: res.patch })
        onClose()
      } else {
        setErrMsg(res.error || '导出失败')
      }
    } catch (e: any) {
      setErrMsg(e?.message || String(e))
    } finally {
      setCommitting(false)
    }
  }

  const activeSlots: any[] = spec?.bom_slots || []
  const mcuSlot = activeSlots.find((s) => s.slot_id === 'mcu')
  const mcuLcsc = mcuSlot ? overrides.mcu || mcuSlot.selected_lcsc : ''
  const mcuPart = mcuSlot?.candidates?.find((c: any) => c.lcsc === mcuLcsc)

  let estCost = 0
  let basicCnt = 0
  for (const s of activeSlots) {
    const sel = overrides[s.slot_id] || s.selected_lcsc
    const part = s.candidates?.find((c: any) => c.lcsc === sel)
    if (part) {
      estCost += Number(part.price_cny || 0) * Number(s.qty || 1)
      if (part.basic_lib) basicCnt += 1
    }
  }
  const basicRatio = activeSlots.length ? Math.round((basicCnt * 1000) / activeSlots.length) / 10 : 0

  return (
    <div className="fixed inset-0 z-50 bg-black/65 flex items-center justify-center p-4" onClick={onClose}>
      <div
        className="w-[1060px] max-w-[96vw] h-[660px] max-h-[90vh] bg-[#1e1e1e] border border-[#454545] rounded-lg shadow-2xl flex flex-col overflow-hidden text-xs"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="px-4 py-2.5 bg-[#252526] border-b border-[#333337] flex items-center justify-between shrink-0">
          <div className="flex items-center gap-2">
            <ClipboardList size={16} className="text-[#4fc1ff]" />
            <span className="font-semibold text-[13px] text-[#f0f0f0]">需求拆解与元器件选型工作台</span>
            <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-900/50 text-emerald-300">
              真实立创商城 C 编号 · 嘉立创 SMT 基础库优先
            </span>
          </div>
          <button onClick={onClose} className="p-1 rounded hover:bg-[#3c3c3c] text-[#aaa] hover:text-white">
            <X size={15} />
          </button>
        </div>

        {/* Dual-Pane Body */}
        <div className="flex-1 flex min-h-0 overflow-hidden">
          {/* Left Pane: Requirement Prompt & Guided Constraints */}
          <div className="w-[340px] shrink-0 bg-[#252526] border-r border-[#333337] p-3 flex flex-col gap-3 overflow-y-auto">
            <div className="space-y-1.5">
              <div className="text-[10.5px] font-semibold text-[#aaa]">快速场景模板</div>
              <div className="flex flex-col gap-1">
                {PRESETS.map((p) => (
                  <button
                    key={p.label}
                    onClick={() => {
                      setReqText(p.text)
                      setVoltage(p.voltage)
                      setLayers(p.layers)
                      setInterfaces(p.interfaces)
                      runDecompose(p)
                    }}
                    className="text-left px-2.5 py-1.5 rounded bg-[#1e1e1e] hover:bg-[#2f3338] border border-[#333337] text-[#ddd] text-[11px]"
                  >
                    ⚡ {p.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="space-y-1">
              <div className="text-[10.5px] font-semibold text-[#aaa]">一句话需求描述</div>
              <textarea
                value={reqText}
                onChange={(e) => setReqText(e.target.value)}
                rows={4}
                placeholder="例如：设计一块 24V 15A 带 CAN 与 Type-C 的无刷电机驱动板…"
                className="w-full p-2 rounded bg-[#141416] border border-[#3c3c3c] outline-none focus:border-[#007acc] text-[#eee] leading-relaxed resize-none"
              />
            </div>

            <div className="space-y-1">
              <div className="text-[10.5px] font-semibold text-[#aaa]">供电电压边界</div>
              <div className="grid grid-cols-4 gap-1">
                {['5V', '12V', '24V', '36V'].map((v) => (
                  <button
                    key={v}
                    onClick={() => setVoltage(v)}
                    className={`py-1 rounded border text-[11px] ${
                      voltage === v ? 'bg-[#007acc] border-[#007acc] text-white' : 'bg-[#1e1e1e] border-[#3c3c3c] text-[#bbb]'
                    }`}
                  >
                    {v}
                  </button>
                ))}
              </div>
            </div>

            <div className="space-y-1">
              <div className="text-[10.5px] font-semibold text-[#aaa]">通信总线需求</div>
              <div className="grid grid-cols-4 gap-1">
                {['CAN', 'RS485', 'USB', 'I2C'].map((ifc) => (
                  <button
                    key={ifc}
                    onClick={() => toggleIface(ifc)}
                    className={`py-1 rounded border text-[11px] ${
                      interfaces.includes(ifc) ? 'bg-[#007acc]/35 border-[#4fc1ff] text-[#9cdcfe]' : 'bg-[#1e1e1e] border-[#3c3c3c] text-[#999]'
                    }`}
                  >
                    {ifc}
                  </button>
                ))}
              </div>
            </div>

            <div className="space-y-1">
              <div className="text-[10.5px] font-semibold text-[#aaa]">PCB 叠层目标</div>
              <div className="grid grid-cols-2 gap-1.5">
                <button
                  onClick={() => setLayers(4)}
                  className={`py-1.5 rounded border text-[11px] ${
                    layers === 4 ? 'bg-[#007acc] border-[#007acc] text-white' : 'bg-[#1e1e1e] border-[#3c3c3c] text-[#bbb]'
                  }`}
                >
                  4层 JLC7628
                </button>
                <button
                  onClick={() => setLayers(2)}
                  className={`py-1.5 rounded border text-[11px] ${
                    layers === 2 ? 'bg-[#007acc] border-[#007acc] text-white' : 'bg-[#1e1e1e] border-[#3c3c3c] text-[#bbb]'
                  }`}
                >
                  2层 1.6mm
                </button>
              </div>
            </div>

            <button
              onClick={() => runDecompose()}
              disabled={busy}
              className="mt-auto w-full py-2 rounded bg-[#007acc] hover:bg-[#1a8cd8] disabled:opacity-50 text-white font-semibold flex items-center justify-center gap-1.5"
            >
              {busy ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />}
              {busy ? '正在拆解选型…' : 'AI 拆解需求并生成选型'}
            </button>

            {errMsg && <div className="p-2 rounded bg-rose-950/60 border border-rose-700/50 text-rose-300 text-[10.5px]">{errMsg}</div>}
          </div>

          {/* Right Pane: Structured BOM, Pinmux & Power Tree */}
          <div className="flex-1 flex flex-col min-w-0 bg-[#1e1e1e]">
            {!spec ? (
              <div className="flex-1 flex flex-col items-center justify-center text-[#888] gap-2 p-6">
                <ClipboardList size={42} className="opacity-30" />
                <div className="text-sm text-[#bbb]">输入一句话硬件需求，或点击左侧模板一键拆解</div>
                <div className="text-[11px]">自动生成电源树、无冲突 MCU 引脚预算与可导入嘉立创 SMT 的真实立创 BOM</div>
              </div>
            ) : (
              <>
                {/* Summary KPIs */}
                <div className="px-4 py-2 bg-[#1a222b] border-b border-[#2c3a47] grid grid-cols-4 gap-3 text-[11px] shrink-0">
                  <div>
                    <div className="text-[#888] text-[10px]">推荐主控</div>
                    <div className="text-[#4fc1ff] font-semibold truncate">{mcuPart?.mpn || '—'}</div>
                  </div>
                  <div>
                    <div className="text-[#888] text-[10px]">嘉立创叠层</div>
                    <div className="text-[#ffd23f] font-semibold">{spec.layers}层 · {spec.stackup_id}</div>
                  </div>
                  <div>
                    <div className="text-[#888] text-[10px]">SMT 基础库占比</div>
                    <div className="text-emerald-300 font-semibold">{basicRatio}% ({basicCnt}/{activeSlots.length})</div>
                  </div>
                  <div>
                    <div className="text-[#888] text-[10px]">单板预估 BOM</div>
                    <div className="text-[#f0f0f0] font-semibold">¥{estCost.toFixed(2)}</div>
                  </div>
                </div>

                {/* Sub Tabs */}
                <div className="px-3 h-8 bg-[#252526] border-b border-[#333337] flex items-center gap-4 text-[11px] shrink-0">
                  <button onClick={() => setTab('bom')} className={`h-full flex items-center gap-1 border-b-2 ${tab === 'bom' ? 'border-[#007acc] text-white' : 'border-transparent text-[#888]'}`}>
                    <Cpu size={12} /> 元器件选型与立创 BOM ({activeSlots.length})
                  </button>
                  <button onClick={() => setTab('pinmux')} className={`h-full flex items-center gap-1 border-b-2 ${tab === 'pinmux' ? 'border-[#007acc] text-white' : 'border-transparent text-[#888]'}`}>
                    <Zap size={12} /> MCU 外设与引脚防冲突 ({spec.peripheral_budget?.length || 0})
                  </button>
                  <button onClick={() => setTab('power')} className={`h-full flex items-center gap-1 border-b-2 ${tab === 'power' ? 'border-[#007acc] text-white' : 'border-transparent text-[#888]'}`}>
                    <Layers size={12} /> 电源树与澄清项
                  </button>
                </div>

                {/* Tab Body */}
                <div className="flex-1 overflow-y-auto p-3">
                  {tab === 'bom' && (
                    <table className="w-full text-left border-collapse text-[11px]">
                      <thead>
                        <tr className="text-[#999] border-b border-[#333337]">
                          <th className="py-1.5 px-2">位号</th>
                          <th className="py-1.5 px-2">功能槽位</th>
                          <th className="py-1.5 px-2">主推/切换型号</th>
                          <th className="py-1.5 px-2">立创编号</th>
                          <th className="py-1.5 px-2">封装</th>
                          <th className="py-1.5 px-2">库别</th>
                          <th className="py-1.5 px-2 text-right">数量</th>
                        </tr>
                      </thead>
                      <tbody>
                        {activeSlots.map((slot) => {
                          const sel = overrides[slot.slot_id] || slot.selected_lcsc
                          const part = slot.candidates?.find((c: any) => c.lcsc === sel) || slot.candidates?.[0]
                          return (
                            <tr key={slot.slot_id} className="border-b border-[#2a2a2e] hover:bg-[#252528]">
                              <td className="py-1.5 px-2 font-mono text-[#dcb67a] whitespace-nowrap">{slot.designator}</td>
                              <td className="py-1.5 px-2 text-[#e0e0e0]">
                                <div>{slot.role}</div>
                                <div className="text-[9.5px] text-[#888] truncate max-w-[190px]" title={slot.reason}>{slot.reason}</div>
                              </td>
                              <td className="py-1.5 px-2">
                                {slot.candidates?.length > 1 ? (
                                  <select
                                    value={sel}
                                    onChange={(e) => setOverrides((o) => ({ ...o, [slot.slot_id]: e.target.value }))}
                                    className="px-1.5 py-0.5 rounded bg-[#141416] border border-[#3c3c3c] text-[#4fc1ff] text-[10.5px]"
                                  >
                                    {slot.candidates.map((c: any) => (
                                      <option key={c.lcsc} value={c.lcsc}>{c.mpn} (¥{c.price_cny})</option>
                                    ))}
                                  </select>
                                ) : (
                                  <span className="text-[#4fc1ff] font-medium">{part?.mpn}</span>
                                )}
                              </td>
                              <td className="py-1.5 px-2 font-mono text-[#b5cea8]">{part?.lcsc}</td>
                              <td className="py-1.5 px-2 text-[#ccc]">{part?.package}</td>
                              <td className="py-1.5 px-2">
                                <span className={`px-1.5 py-0.2 rounded text-[9.5px] ${part?.basic_lib ? 'bg-emerald-900/50 text-emerald-300' : 'bg-amber-900/40 text-amber-300'}`}>
                                  {part?.basic_lib ? '基础库' : '扩展库'}
                                </span>
                              </td>
                              <td className="py-1.5 px-2 text-right font-mono">{slot.qty}</td>
                            </tr>
                          )
                        })}
                      </tbody>
                    </table>
                  )}

                  {tab === 'pinmux' && (
                    <div className="space-y-2">
                      {(spec.peripheral_budget || []).map((pb: any, i: number) => (
                        <div key={i} className="p-2.5 rounded bg-[#252526] border border-[#333337] flex items-start justify-between gap-3">
                          <div>
                            <div className="font-semibold text-[#4fc1ff]">{pb.peripheral}</div>
                            <div className="font-mono text-[#ffd23f] mt-0.5">{pb.pins}</div>
                            <div className="text-[#aaa] text-[10.5px] mt-0.5">{pb.note}</div>
                          </div>
                          <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-900/40 text-emerald-300 flex items-center gap-1 shrink-0">
                            <CheckCircle2 size={10} /> 无冲突
                          </span>
                        </div>
                      ))}
                    </div>
                  )}

                  {tab === 'power' && (
                    <div className="space-y-3">
                      <div className="space-y-1.5">
                        <div className="text-[11px] font-semibold text-[#ddd]">推荐电源树架构</div>
                        {(spec.power_tree || []).map((pt: any, i: number) => (
                          <div key={i} className="p-2 rounded bg-[#252526] border border-[#333337]">
                            <div className="flex justify-between">
                              <span className="text-[#ffd23f] font-medium">{pt.stage}</span>
                              <span className="font-mono text-emerald-300">{pt.rail}</span>
                            </div>
                            <div className="text-[#ccc] mt-0.5">{pt.part}</div>
                            <div className="text-[#888] text-[10px]">{pt.note}</div>
                          </div>
                        ))}
                      </div>
                      <div className="space-y-1.5">
                        <div className="text-[11px] font-semibold text-[#ddd]">关键设计边界核对</div>
                        <div className="grid grid-cols-2 gap-2">
                          {(spec.clarifying_questions || []).map((q: any) => (
                            <div key={q.id} className="p-2 rounded bg-[#252526] border border-[#333337]">
                              <div className="text-[#aaa] text-[10px]">{q.label}</div>
                              <div className="text-[#4fc1ff] font-medium mt-0.5">{q.default}</div>
                            </div>
                          ))}
                        </div>
                      </div>
                    </div>
                  )}
                </div>

                {/* Footer Action Bar */}
                <div className="px-4 py-2.5 bg-[#252526] border-t border-[#333337] flex items-center justify-between gap-2 shrink-0">
                  <div className="text-[10.5px] text-[#999]">
                    点击确认后：写入 <code>Hardware/BOM_JLCPCB_SMT.csv</code> + <code>hardware_spec.json</code> 并向 Monaco DiffEditor 提交 <code>User/board_pinmux.h</code>
                  </div>
                  <button
                    onClick={runCommit}
                    disabled={committing}
                    className="px-3.5 py-1.5 rounded bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white font-semibold flex items-center gap-1.5 shrink-0"
                  >
                    {committing ? <Loader2 size={13} className="animate-spin" /> : <Rocket size={13} />}
                    确认选型：导出 BOM + 生成引脚头文件
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
