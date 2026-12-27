import React from 'react'
import { AlertTriangle, CheckCircle2, Copy, Plus, RefreshCw, ShieldCheck, Trash2 } from 'lucide-react'

interface Props {
  mode: 'topology' | 'pinmux' | 'header'
  spec: any
  onChangeSpec: (next: any, revalidate?: boolean) => void
  onRevalidate: () => void
  onNotify: (msg: string) => void
}

const GROUP_STYLE: Record<string, { fill: string; stroke: string; title: string }> = {
  power: { fill: '#2c2214', stroke: '#d99b26', title: '#ffd27d' },
  mcu: { fill: '#13273a', stroke: '#007acc', title: '#7cc4ff' },
  act: { fill: '#2d1a23', stroke: '#e05a84', title: '#ff9fbb' },
  io: { fill: '#152b23', stroke: '#2fb17f', title: '#84ecc3' },
  mem: { fill: '#231c33', stroke: '#9b72e8', title: '#ceb8ff' },
}

export const ArchTopologyAndPinmuxPane: React.FC<Props> = ({
  mode, spec, onChangeSpec, onRevalidate, onNotify,
}) => {
  if (mode === 'topology') {
    const graph = spec?.topology_graph || { nodes: [], edges: [] }
    const nodes: any[] = graph.nodes || []
    const edges: any[] = graph.edges || []
    const powerNodes = nodes.filter((n) => n.group === 'power')
    const mcuNodes = nodes.filter((n) => n.group === 'mcu')
    const rightNodes = nodes.filter((n) => !['power', 'mcu'].includes(n.group))
    const colPos = new Map<string, { x: number; y: number }>()
    const bw = 154
    const bh = 50
    powerNodes.forEach((n, i) => colPos.set(n.id, { x: 24, y: 26 + i * 74 }))
    mcuNodes.forEach((n, i) => colPos.set(n.id, { x: 240, y: Math.max(40, (Math.max(powerNodes.length, rightNodes.length) * 68) / 2 - 26 + i * 74) }))
    rightNodes.forEach((n, i) => colPos.set(n.id, { x: 472, y: 20 + i * 68 }))
    const svgH = Math.max(210, Math.max(powerNodes.length, rightNodes.length) * 70 + 36)

    const dfmList: any[] = spec?.dfm_checklist || []
    const notes: string[] = spec?.architecture_notes || []
    const powerTree: any[] = spec?.power_tree || []

    return (
      <div className="h-full overflow-y-auto p-3 space-y-3 text-[11.5px]">
        <div className="rounded border border-[#333338] bg-[#161619] p-2.5">
          <div className="text-[11px] font-semibold text-[#9cdcfe] mb-2">系统拓扑与电源树框图（离线 SVG）</div>
          <svg viewBox={`0 0 650 ${svgH}`} className="w-full h-auto max-h-[290px]">
            <defs>
              <marker id="bmArrow" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto">
                <polygon points="0 0, 8 3, 0 6" fill="#6f9ec4" />
              </marker>
            </defs>
            {edges.map((e, idx) => {
              const a = colPos.get(e.from)
              const b = colPos.get(e.to)
              if (!a || !b) return null
              const sameCol = Math.abs(a.x - b.x) < 10
              const x1 = sameCol ? a.x + bw / 2 : a.x < b.x ? a.x + bw : a.x
              const y1 = sameCol ? a.y + bh : a.y + bh / 2
              const x2 = sameCol ? b.x + bw / 2 : a.x < b.x ? b.x : b.x + bw
              const y2 = sameCol ? b.y : b.y + bh / 2
              const mx = (x1 + x2) / 2
              const my = (y1 + y2) / 2
              return (
                <g key={idx}>
                  <line x1={x1} y1={y1} x2={x2} y2={y2} stroke="#5c85a8" strokeWidth="1.6" markerEnd="url(#bmArrow)" />
                  <rect x={mx - 30} y={my - 8} width="60" height="15" rx="3" fill="#161619" stroke="#2d3c4a" strokeWidth="0.7" />
                  <text x={mx} y={my + 3} textAnchor="middle" fill="#a8cce8" fontSize="9">{e.label}</text>
                </g>
              )
            })}
            {nodes.map((n) => {
              const pos = colPos.get(n.id)
              if (!pos) return null
              const st = GROUP_STYLE[n.group] || GROUP_STYLE.io
              return (
                <g key={n.id} transform={`translate(${pos.x}, ${pos.y})`}>
                  <rect width={bw} height={bh} rx="6" fill={st.fill} stroke={st.stroke} strokeWidth="1.4" />
                  <text x={bw / 2} y="20" textAnchor="middle" fill={st.title} fontSize="11" fontWeight="600">{n.label}</text>
                  <text x={bw / 2} y="37" textAnchor="middle" fill="#c8c8c8" fontSize="9.5">{String(n.sub || '').slice(0, 22)}</text>
                </g>
              )
            })}
          </svg>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
          <div className="rounded border border-[#333338] bg-[#1c1c20] p-2.5 space-y-2">
            <div className="text-[11px] font-semibold text-[#ffd27d]">供电级联说明 (Power Tree)</div>
            {powerTree.map((pt, i) => (
              <div key={i} className="px-2 py-1.5 rounded bg-[#24242a] border border-[#32323a]">
                <div className="flex items-center justify-between">
                  <span className="text-[#eee] font-medium">{pt.stage}</span>
                  <span className="font-mono text-[10px] text-amber-300">{pt.rail}</span>
                </div>
                <div className="text-[10.5px] text-[#9cdcfe] font-mono">{pt.part}</div>
                <div className="text-[10px] text-[#999]">{pt.note}</div>
              </div>
            ))}
            {notes.length > 0 && (
              <div className="pt-1 space-y-1">
                <div className="text-[10.5px] font-semibold text-[#9cdcfe]">架构与迭代备注</div>
                {notes.map((nt, i) => (
                  <div key={i} className="text-[10.5px] text-[#bbb] pl-2 border-l-2 border-[#007acc]/60">{nt}</div>
                ))}
              </div>
            )}
          </div>

          <div className="rounded border border-[#333338] bg-[#1c1c20] p-2.5 space-y-1.5">
            <div className="text-[11px] font-semibold text-emerald-300 flex items-center gap-1">
              <ShieldCheck size={13} /> 可制造性 DFM 检查清单
            </div>
            {dfmList.map((item) => (
              <label key={item.id} className="flex items-start gap-2 px-2 py-1.5 rounded bg-[#232328] hover:bg-[#2a2a31] cursor-pointer">
                <input
                  type="checkbox"
                  checked={Boolean(item.checked)}
                  onChange={(e) => {
                    const nextDfm = dfmList.map((x) => (x.id === item.id ? { ...x, checked: e.target.checked } : x))
                    onChangeSpec({ ...spec, dfm_checklist: nextDfm }, false)
                  }}
                  className="mt-0.5 accent-emerald-500"
                />
                <div className="text-[10.5px] leading-relaxed">
                  <span className={`mr-1.5 px-1 rounded text-[9.5px] ${item.level === 'must' ? 'bg-rose-800/70 text-rose-200' : 'bg-amber-800/70 text-amber-200'}`}>
                    {item.level === 'must' ? '必检' : '建议'}
                  </span>
                  <span className={item.checked ? 'text-[#888] line-through' : 'text-[#ddd]'}>{item.text}</span>
                </div>
              </label>
            ))}
          </div>
        </div>
      </div>
    )
  }

  if (mode === 'pinmux') {
    const budget: any[] = spec?.peripheral_budget || []
    const audit = spec?.pin_audit || { ok: true, conflict_count: 0, conflicts: [], used_pin_count: 0, total_gpio: 38 }
    const conflicts: any[] = audit.conflicts || []

    const updateRow = (idx: number, field: string, value: string) => {
      const next = budget.map((r, i) => (i === idx ? { ...r, [field]: value } : r))
      onChangeSpec({ ...spec, peripheral_budget: next }, false)
    }

    const addRow = () => {
      const next = [...budget, { peripheral: 'USER_IO', pins: 'PC13 (LED_RUN)', macro_prefix: 'PIN_LED', note: '状态指示灯' }]
      onChangeSpec({ ...spec, peripheral_budget: next }, true)
    }

    const delRow = (idx: number) => {
      const next = budget.filter((_, i) => i !== idx)
      onChangeSpec({ ...spec, peripheral_budget: next }, true)
    }

    return (
      <div className="h-full flex flex-col min-h-0">
        <div className={`px-3 py-2 border-b text-[11px] flex items-center justify-between gap-2 shrink-0 ${conflicts.length ? 'bg-rose-950/60 border-rose-700 text-rose-200' : 'bg-emerald-950/40 border-emerald-800/70 text-emerald-200'}`}>
          <div className="flex items-center gap-2 min-w-0">
            {conflicts.length ? <AlertTriangle size={14} className="text-rose-400 shrink-0" /> : <CheckCircle2 size={14} className="text-emerald-400 shrink-0" />}
            <span className="truncate">
              {conflicts.length
                ? `检测到 ${conflicts.length} 处引脚冲突！${conflicts.map((c) => c.message).join(' | ')}`
                : `实时引脚审计通过：已规划 ${audit.used_pin_count || 0} / ${audit.total_gpio || 38} GPIO，0 处冲突（SWD PA13/PA14 已保护）`}
            </span>
          </div>
          <div className="flex items-center gap-1.5 shrink-0">
            <button onClick={addRow} className="px-2 py-0.5 rounded bg-[#2c2c33] hover:bg-[#3a3a44] text-white flex items-center gap-1"><Plus size={11} /> 新增外设</button>
            <button onClick={onRevalidate} className="px-2 py-0.5 rounded bg-[#007acc] hover:bg-[#1a8cd8] text-white flex items-center gap-1"><RefreshCw size={11} /> 重新核验冲突</button>
          </div>
        </div>

        <div className="flex-1 overflow-auto min-h-0">
          <table className="w-full text-[11px] border-collapse">
            <thead className="sticky top-0 bg-[#252528] text-[#bbb]">
              <tr className="border-b border-[#3a3a40]">
                <th className="py-1.5 px-2 text-left w-44">外设名称</th>
                <th className="py-1.5 px-2 text-left">引脚映射 (格式：PA8 (UH) / PB6 (TX))</th>
                <th className="py-1.5 px-2 text-left w-28">宏前缀</th>
                <th className="py-1.5 px-2 text-left w-64">说明</th>
                <th className="py-1.5 px-2 text-center w-10">删</th>
              </tr>
            </thead>
            <tbody>
              {budget.map((row, idx) => (
                <tr key={idx} className="border-b border-[#2b2b30] hover:bg-[#232327]">
                  <td className="p-1.5"><input value={row.peripheral || ''} onChange={(e) => updateRow(idx, 'peripheral', e.target.value)} className="w-full px-1.5 py-0.5 rounded bg-[#161619] border border-[#323238] outline-none font-medium" /></td>
                  <td className="p-1.5"><input value={row.pins || ''} onChange={(e) => updateRow(idx, 'pins', e.target.value)} onBlur={onRevalidate} className="w-full px-1.5 py-0.5 rounded bg-[#161619] border border-[#323238] focus:border-[#007acc] outline-none font-mono text-[#9cdcfe]" /></td>
                  <td className="p-1.5"><input value={row.macro_prefix || ''} onChange={(e) => updateRow(idx, 'macro_prefix', e.target.value)} onBlur={onRevalidate} className="w-full px-1.5 py-0.5 rounded bg-[#161619] border border-[#323238] outline-none font-mono text-[#dcdcaa]" /></td>
                  <td className="p-1.5"><input value={row.note || ''} onChange={(e) => updateRow(idx, 'note', e.target.value)} className="w-full px-1.5 py-0.5 rounded bg-[#161619] border border-[#323238] outline-none text-[#aaa]" /></td>
                  <td className="p-1.5 text-center"><button onClick={() => delRow(idx)} className="text-[#777] hover:text-rose-400"><Trash2 size={12} /></button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    )
  }

  const headerCode: string = spec?.header_preview || '// 点击「重新生成预览」查看可编译 STM32 HAL 头文件'
  return (
    <div className="h-full flex flex-col min-h-0">
      <div className="px-3 py-2 bg-[#212124] border-b border-[#333337] flex items-center justify-between text-[11px] shrink-0">
        <span className="font-mono text-[#9cdcfe]">User/board_pinmux.h（可编译 STM32 HAL GPIOx / GPIO_PIN_n 宏契约）</span>
        <div className="flex items-center gap-2">
          <button onClick={onRevalidate} className="px-2 py-0.5 rounded bg-[#2d2d34] hover:bg-[#3a3a42] text-[#ddd] flex items-center gap-1"><RefreshCw size={11} /> 刷新头文件</button>
          <button onClick={() => { navigator.clipboard?.writeText(headerCode); onNotify('已复制 User/board_pinmux.h 内容') }} className="px-2 py-0.5 rounded bg-[#007acc] hover:bg-[#1a8cd8] text-white flex items-center gap-1"><Copy size={11} /> 复制 C 头文件</button>
        </div>
      </div>
      <pre className="flex-1 overflow-auto p-3 bg-[#141416] text-[#d4d4d4] font-mono text-[11.5px] leading-relaxed select-text">
        {headerCode}
      </pre>
    </div>
  )
}
