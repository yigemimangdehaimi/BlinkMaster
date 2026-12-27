import React, { useMemo, useState } from 'react'
import { AlertTriangle, Copy, ExternalLink, FileText, Loader2, Minus, Plus, RefreshCw, Search, Sparkles, Trash2 } from 'lucide-react'
import { archApi } from '../../api/client'

interface Props {
  spec: any
  onChangeSpec: (next: any, revalidate?: boolean) => void
  onOpenLiveSearch: (targetSlotId: string, seedQuery?: string) => void
  onNotify: (msg: string) => void
}

export const ArchBomTablePane: React.FC<Props> = ({ spec, onChangeSpec, onOpenLiveSearch, onNotify }) => {
  const [filterText, setFilterText] = useState('')
  const [extOnly, setExtOnly] = useState(false)
  const [refreshing, setRefreshing] = useState(false)
  const [customLcsc, setCustomLcsc] = useState('')
  const [customRole, setCustomRole] = useState('')
  const [customDesig, setCustomDesig] = useState('U_EXT')

  const slots: any[] = spec?.bom_slots || []
  const summary = spec?.summary || {}
  const stockAlerts: any[] = spec?.stock_alerts || []

  const lookupPart = (slot: any) => {
    const cands: any[] = slot.candidates || []
    return cands.find((c) => c.lcsc === slot.selected_lcsc) || cands[0] || null
  }

  const filteredSlots = useMemo(() => {
    const q = filterText.trim().toLowerCase()
    return slots.filter((s) => {
      const part = lookupPart(s)
      if (extOnly && part?.basic_lib) return false
      if (!q) return true
      const blob = `${s.role} ${s.designator} ${s.selected_lcsc} ${part?.mpn || ''} ${part?.package || ''} ${part?.brand || ''}`.toLowerCase()
      return blob.includes(q)
    })
  }, [slots, filterText, extOnly])

  const updateSlot = (slotId: string, updater: (s: any) => any) => {
    const nextSlots = slots.map((s) => (s.slot_id === slotId ? updater({ ...s }) : s))
    onChangeSpec({ ...spec, bom_slots: nextSlots }, true)
  }

  const deleteSlot = (slotId: string) => {
    onChangeSpec({ ...spec, bom_slots: slots.filter((s) => s.slot_id !== slotId) }, true)
  }

  const addCustomPart = async () => {
    const code = customLcsc.trim().toUpperCase()
    if (!/^C\d+$/.test(code)) return onNotify('请输入合法的立创编号，如 C97521')
    const live = await archApi.searchLcscLive({ query: code, in_stock_only: false, page_size: 3 }).catch(() => null)
    const exact = (live?.items || []).find((x: any) => x.lcsc === code)
    const part = exact || {
      lcsc: code, mpn: customRole.trim() || code, brand: 'Custom', category: 'custom',
      package: 'SMD', basic_lib: false, price_cny: 0, stock: 0, summary: '自定义 C 编号',
      lcsc_url: `https://so.szlcsc.com/global.html?k=${code}`,
    }
    const nextSlot = {
      slot_id: `custom_${code.toLowerCase()}_${Date.now().toString(36)}`,
      role: customRole.trim() || part.category || `自定义器件 (${code})`,
      designator: customDesig.trim() || `U${slots.length + 1}`,
      qty: 1,
      selected_lcsc: code,
      reason: exact ? `立创实时匹配：${exact.summary}` : '用户手动录入立创编码',
      candidates: [part],
    }
    onChangeSpec({ ...spec, bom_slots: [...slots, nextSlot] }, true)
    setCustomLcsc('')
    setCustomRole('')
    onNotify(exact ? `已实时核验并加入 ${exact.mpn} (${code}, 库存 ${exact.stock})` : `已追加自定义立创器件 ${code}`)
  }

  const optimizeBasicLib = () => {
    let switched = 0
    const nextSlots = slots.map((s) => {
      const cur = lookupPart(s)
      if (cur && !cur.basic_lib) {
        const alt = (s.candidates || []).find((c: any) => c.basic_lib)
        if (alt) {
          switched += 1
          return { ...s, selected_lcsc: alt.lcsc }
        }
      }
      return s
    })
    onChangeSpec({ ...spec, bom_slots: nextSlots }, true)
    onNotify(switched > 0 ? `已切换 ${switched} 项器件至嘉立创基础库` : '当前候选器件中已无可切换的基础库替代项')
  }

  const handleRefreshLive = async () => {
    setRefreshing(true)
    try {
      const res = await archApi.refreshBomLive(spec)
      if (res?.ok && res.spec) {
        onChangeSpec(res.spec, false)
        const alerts = (res.stock_alerts || []).length
        onNotify(res.online ? `已同步 ${res.refreshed_count}/${res.total_unique} 项立创实时库存与人民币阶梯价${alerts ? `（⚠ ${alerts} 项低库存预警）` : ''}` : '当前离线，已保留本地缓存价格')
      } else {
        onNotify(res?.error || '同步实时库存失败')
      }
    } finally {
      setRefreshing(false)
    }
  }

  return (
    <div className="h-full flex flex-col min-h-0">
      <div className="px-3 py-2 bg-[#212124] border-b border-[#333337] flex flex-wrap items-center justify-between gap-2 text-[11px] shrink-0">
        <div className="flex items-center gap-2">
          <div className="relative">
            <Search size={12} className="absolute left-2 top-1.5 text-[#888]" />
            <input value={filterText} onChange={(e) => setFilterText(e.target.value)} placeholder="筛选型号 / 位号 / C编号…" className="pl-6 pr-2 py-1 rounded bg-[#141416] border border-[#3a3a40] focus:border-[#007acc] outline-none w-44" />
          </div>
          <label className="flex items-center gap-1 text-[#bbb] cursor-pointer">
            <input type="checkbox" checked={extOnly} onChange={(e) => setExtOnly(e.target.checked)} className="accent-amber-500" />
            仅扩展库
          </label>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <button onClick={handleRefreshLive} disabled={refreshing} className="px-2.5 py-1 rounded bg-sky-700/85 hover:bg-sky-600 disabled:opacity-50 text-white flex items-center gap-1" title="调用立创商城 API 更新全表实时现货库存与人民币单价">
            {refreshing ? <Loader2 size={12} className="animate-spin" /> : <RefreshCw size={12} />}
            同步立创实时库存/价
          </button>
          <button onClick={optimizeBasicLib} className="px-2.5 py-1 rounded bg-emerald-700/80 hover:bg-emerald-600 text-white flex items-center gap-1">
            <Sparkles size={12} /> 切基础库
          </button>
          <button onClick={() => onOpenLiveSearch('', '')} className="px-2.5 py-1 rounded bg-[#007acc] hover:bg-[#1a8cd8] text-white flex items-center gap-1">
            <Search size={12} /> 立创商城搜料/添料
          </button>
        </div>
      </div>

      {stockAlerts.length > 0 && (
        <div className="px-3 py-1.5 bg-amber-950/60 border-b border-amber-700/70 text-[10.5px] text-amber-200 flex items-center gap-2 shrink-0">
          <AlertTriangle size={13} className="text-amber-400 shrink-0" />
          <span className="truncate">{stockAlerts.map((a) => a.message).join(' | ')}</span>
        </div>
      )}

      <div className="px-3 py-1.5 bg-[#1a1a1f] border-b border-[#303036] flex flex-wrap items-center gap-1.5 text-[10.5px] shrink-0">
        <span className="text-[#888]">快录 C 编号（自动联网核验）：</span>
        <input value={customLcsc} onChange={(e) => setCustomLcsc(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && addCustomPart()} placeholder="如 C97521" className="w-24 px-2 py-0.5 rounded bg-[#141416] border border-[#3a3a40] font-mono outline-none" />
        <input value={customRole} onChange={(e) => setCustomRole(e.target.value)} placeholder="功能说明 (可选)" className="w-32 px-2 py-0.5 rounded bg-[#141416] border border-[#3a3a40] outline-none" />
        <input value={customDesig} onChange={(e) => setCustomDesig(e.target.value)} placeholder="位号" className="w-16 px-2 py-0.5 rounded bg-[#141416] border border-[#3a3a40] font-mono outline-none" />
        <button onClick={addCustomPart} className="px-2 py-0.5 rounded bg-[#35353d] hover:bg-[#464652] text-white">核验并加入</button>
      </div>

      <div className="flex-1 overflow-auto min-h-0">
        <table className="w-full text-[11px] border-collapse">
          <thead className="sticky top-0 bg-[#252528] text-[#bbb] z-10">
            <tr className="border-b border-[#3a3a40]">
              <th className="py-1.5 px-2 text-left w-32">功能角色</th>
              <th className="py-1.5 px-2 text-left w-20">位号</th>
              <th className="py-1.5 px-2 text-left">选型型号 / 备选</th>
              <th className="py-1.5 px-2 text-left w-24">立创编号</th>
              <th className="py-1.5 px-2 text-left w-24">封装</th>
              <th className="py-1.5 px-2 text-center w-16">库类型</th>
              <th className="py-1.5 px-2 text-right w-16">库存</th>
              <th className="py-1.5 px-2 text-center w-22">数量</th>
              <th className="py-1.5 px-2 text-right w-16">小计(¥)</th>
              <th className="py-1.5 px-2 text-center w-24">替代/资料</th>
            </tr>
          </thead>
          <tbody>
            {filteredSlots.map((s) => {
              const part = lookupPart(s)
              const qty = Math.max(1, Number(s.qty || 1))
              const lineCost = part ? Number(part.price_cny || 0) * qty : 0
              const stock = part?.stock
              const stockText = typeof stock === 'number' && stock > 0 ? (stock >= 10000 ? `${(stock / 10000).toFixed(1)}w` : String(stock)) : '—'
              const lcscUrl = part?.lcsc_url || `https://so.szlcsc.com/global.html?k=${s.selected_lcsc}`
              return (
                <tr key={s.slot_id} className="border-b border-[#2b2b30] hover:bg-[#232327]">
                  <td className="py-1.5 px-2">
                    <div className="text-[#e6e6e6] font-medium truncate max-w-[130px]" title={s.reason}>{s.role}</div>
                    <div className="text-[9.5px] text-[#777] truncate max-w-[130px]" title={s.reason}>{s.reason}</div>
                  </td>
                  <td className="py-1.5 px-2">
                    <input value={s.designator || ''} onChange={(e) => updateSlot(s.slot_id, (x) => ({ ...x, designator: e.target.value }))} className="w-full px-1.5 py-0.5 rounded bg-[#161619] border border-[#323238] focus:border-[#007acc] font-mono outline-none" />
                  </td>
                  <td className="py-1.5 px-2">
                    {(s.candidates || []).length > 1 ? (
                      <select value={s.selected_lcsc} onChange={(e) => updateSlot(s.slot_id, (x) => ({ ...x, selected_lcsc: e.target.value }))} className="w-full px-1.5 py-0.5 rounded bg-[#161619] border border-[#3c3c44] focus:border-[#007acc] font-mono text-[#9cdcfe] outline-none">
                        {s.candidates.map((c: any) => (
                          <option key={c.lcsc} value={c.lcsc}>{c.mpn} ({c.basic_lib ? '基础' : '扩展'} · ¥{Number(c.price_cny || 0).toFixed(c.price_cny < 0.1 ? 3 : 2)})</option>
                        ))}
                      </select>
                    ) : (
                      <span className="font-mono text-[#9cdcfe]">{part?.mpn || s.selected_lcsc}</span>
                    )}
                  </td>
                  <td className="py-1.5 px-2">
                    <button onClick={() => { navigator.clipboard?.writeText(s.selected_lcsc); onNotify(`已复制立创编号 ${s.selected_lcsc}`) }} className="flex items-center gap-1 font-mono text-[#dcdcaa] hover:underline">
                      {s.selected_lcsc} <Copy size={10} />
                    </button>
                  </td>
                  <td className="py-1.5 px-2 font-mono text-[#aaa] truncate max-w-[96px]">{part?.package || 'SMD'}</td>
                  <td className="py-1.5 px-2 text-center">
                    <span className={`px-1.5 py-0.5 rounded text-[9.5px] ${part?.basic_lib ? 'bg-emerald-800/60 text-emerald-200' : 'bg-amber-800/60 text-amber-200'}`}>
                      {part?.basic_lib ? '基础库' : '扩展库'}
                    </span>
                  </td>
                  <td className={`py-1.5 px-2 text-right font-mono ${typeof stock === 'number' && stock > 0 ? (stock >= 1000 ? 'text-emerald-300' : 'text-amber-300') : 'text-[#666]'}`}>{stockText}</td>
                  <td className="py-1.5 px-2">
                    <div className="flex items-center justify-center gap-1">
                      <button onClick={() => updateSlot(s.slot_id, (x) => ({ ...x, qty: Math.max(1, Number(x.qty || 1) - 1) }))} className="w-5 h-5 rounded bg-[#2d2d33] hover:bg-[#3c3c44] flex items-center justify-center"><Minus size={10} /></button>
                      <span className="w-5 text-center font-mono">{qty}</span>
                      <button onClick={() => updateSlot(s.slot_id, (x) => ({ ...x, qty: Number(x.qty || 1) + 1 }))} className="w-5 h-5 rounded bg-[#2d2d33] hover:bg-[#3c3c44] flex items-center justify-center"><Plus size={10} /></button>
                    </div>
                  </td>
                  <td className="py-1.5 px-2 text-right font-mono text-[#e2c08d]">{lineCost.toFixed(2)}</td>
                  <td className="py-1.5 px-2">
                    <div className="flex items-center justify-center gap-1">
                      <button onClick={() => onOpenLiveSearch(s.slot_id, part?.mpn || s.role)} className="px-1.5 py-0.5 rounded bg-[#283646] hover:bg-[#34495f] text-[#9cdcfe] text-[9.5px]" title="去立创商城搜替代料">搜替代</button>
                      <a href={lcscUrl} target="_blank" rel="noreferrer" className="text-[#4fc1ff] hover:text-white" title="打开立创商城商品页"><ExternalLink size={11} /></a>
                      {part?.datasheet_url && <a href={part.datasheet_url} target="_blank" rel="noreferrer" className="text-amber-300 hover:text-white" title="打开 PDF 手册"><FileText size={11} /></a>}
                      <button onClick={() => deleteSlot(s.slot_id)} className="text-[#777] hover:text-rose-400" title="删除"><Trash2 size={11} /></button>
                    </div>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>

      <div className="px-3 py-1.5 bg-[#1b1b1e] border-t border-[#333337] flex flex-wrap items-center justify-between gap-2 text-[11px] shrink-0">
        <span className="text-[#aaa]">
          共 <b className="text-white">{summary.total_unique_parts ?? slots.length}</b> 类 · <b className="text-white">{summary.total_placements ?? 0}</b> 焊点 · 基础库 <b className="text-emerald-300">{summary.basic_lib_count ?? 0}</b> · 扩展库 <b className="text-amber-300">{summary.extended_lib_count ?? 0}</b>
        </span>
        <span className="font-mono text-[#ddd]">
          器件 ¥{Number(summary.estimated_bom_cny || 0).toFixed(2)} + 换料费 ¥{Number(summary.estimated_jlc_feeder_fee_cny || 0).toFixed(2)} = <b className="text-[#4fc1ff]">预计 SMT ¥{Number(summary.estimated_total_smt_cny || 0).toFixed(2)}</b>
        </span>
      </div>
    </div>
  )
}
