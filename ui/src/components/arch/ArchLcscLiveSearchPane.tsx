import React, { useEffect, useState } from 'react'
import { Copy, ExternalLink, FileText, Loader2, Plus, RefreshCw, Repeat2, Search, Wifi, WifiOff } from 'lucide-react'
import { archApi } from '../../api/client'

const QUICK_QUERIES = [
  'STM32G431', 'GD32F303', '降压 36V 3A', 'LDO 3.3V SOT-23-5',
  '100nF 0402', 'CH224K PD', 'SHT30', 'CAN收发器', 'W25Q128', 'TMC2209',
]

interface Props {
  spec: any
  targetSlotId: string
  initialQuery?: string
  onTargetSlotChange: (slotId: string) => void
  onSelectPart: (part: any, mode: 'add' | 'replace' | 'alt') => void
  onNotify: (msg: string) => void
}

export const ArchLcscLiveSearchPane: React.FC<Props> = ({
  spec, targetSlotId, initialQuery, onTargetSlotChange, onSelectPart, onNotify,
}) => {
  const [query, setQuery] = useState(initialQuery || 'STM32G431')
  const [source, setSource] = useState('auto')
  const [libType, setLibType] = useState('all')
  const [pkg, setPkg] = useState('')
  const [brand, setBrand] = useState('')
  const [sortBy, setSortBy] = useState('relevance')
  const [inStockOnly, setInStockOnly] = useState(true)
  const [smtOnly, setSmtOnly] = useState(false)
  const [minStock, setMinStock] = useState(0)
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState<any | null>(null)

  const slots: any[] = spec?.bom_slots || []
  const targetSlot = slots.find((s) => s.slot_id === targetSlotId) || null

  const runSearch = async (overrideQuery?: string) => {
    const q = (overrideQuery ?? query).trim()
    setLoading(true)
    try {
      const res = await archApi.searchLcscLive({
        query: q,
        source,
        library_type: libType,
        package: pkg,
        brand,
        sort_by: sortBy,
        in_stock_only: inStockOnly,
        smt_only: smtOnly,
        min_stock: minStock,
        page_size: 30,
      })
      if (res?.ok) {
        setResult(res)
      } else {
        onNotify(res?.error || '立创搜索失败')
      }
    } catch (e: any) {
      onNotify(e?.message || String(e))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (initialQuery) {
      setQuery(initialQuery)
      runSearch(initialQuery)
    } else if (!result) {
      runSearch('STM32G431')
    }
  }, [initialQuery])

  const items: any[] = result?.items || []
  const facets = result?.facets || { packages: [], brands: [], categories: [] }

  const fmtStock = (n: number) => {
    if (n >= 10000) return `${(n / 10000).toFixed(1)}w`
    return String(n)
  }

  return (
    <div className="h-full flex flex-col min-h-0 text-[11px]">
      <div className="p-2.5 bg-[#1e1e23] border-b border-[#333337] space-y-2 shrink-0">
        <div className="flex flex-wrap items-center gap-1.5">
          <div className="relative flex-1 min-w-[220px]">
            <Search size={13} className="absolute left-2 top-1.5 text-[#888]" />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && runSearch()}
              placeholder="直搜立创商城 50万+ 器件：型号 / C编号 / 中文参数（如：降压 36V 3A、GD32F303、SHT30）"
              className="w-full pl-7 pr-2 py-1 rounded bg-[#121215] border border-[#3e3e48] focus:border-[#007acc] outline-none text-[#eee]"
            />
          </div>
          <button
            onClick={() => runSearch()}
            disabled={loading}
            className="px-3 py-1 rounded bg-[#007acc] hover:bg-[#1a8cd8] disabled:opacity-50 text-white font-medium flex items-center gap-1"
          >
            {loading ? <Loader2 size={12} className="animate-spin" /> : <Search size={12} />}
            搜索立创商城
          </button>
          <select
            value={source}
            onChange={(e) => setSource(e.target.value)}
            className="px-2 py-1 rounded bg-[#141418] border border-[#3a3a44] outline-none text-[#ddd]"
            title="切换检索数据源"
          >
            <option value="auto">智能融合 (立创￥ + SMT筛库)</option>
            <option value="lceda_cn">立创商城国内仓 (RMB)</option>
            <option value="jlcpcb_smt">嘉立创 SMT 服务端筛库</option>
            <option value="jlceda_bridge">嘉立创 EDA 桌面系统库</option>
          </select>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select value={libType} onChange={(e) => setLibType(e.target.value)} className="px-2 py-1 rounded bg-[#141418] border border-[#3a3a44] outline-none">
            <option value="all">全部库属性</option>
            <option value="basic">仅基础库 (免¥20换料费)</option>
            <option value="preferred">优选 / 免换料费</option>
            <option value="extended">扩展库</option>
          </select>

          <input
            list="lcsc-pkg-facets"
            value={pkg}
            onChange={(e) => setPkg(e.target.value)}
            placeholder="封装筛选 (如 0402)"
            className="w-32 px-2 py-1 rounded bg-[#141418] border border-[#3a3a44] outline-none"
          />
          <datalist id="lcsc-pkg-facets">
            {(facets.packages || []).map((p: string) => <option key={p} value={p} />)}
          </datalist>

          <input
            list="lcsc-brand-facets"
            value={brand}
            onChange={(e) => setBrand(e.target.value)}
            placeholder="品牌筛选"
            className="w-28 px-2 py-1 rounded bg-[#141418] border border-[#3a3a44] outline-none"
          />
          <datalist id="lcsc-brand-facets">
            {(facets.brands || []).map((b: string) => <option key={b} value={b} />)}
          </datalist>

          <select value={sortBy} onChange={(e) => setSortBy(e.target.value)} className="px-2 py-1 rounded bg-[#141418] border border-[#3a3a44] outline-none">
            <option value="relevance">综合匹配</option>
            <option value="stock_desc">库存从高到低</option>
            <option value="price_asc">单价从低到高</option>
            <option value="price_desc">单价从高到低</option>
          </select>

          <select value={minStock} onChange={(e) => setMinStock(Number(e.target.value))} className="px-2 py-1 rounded bg-[#141418] border border-[#3a3a44] outline-none">
            <option value={0}>不限最低库存</option>
            <option value={100}>库存 ≥ 100</option>
            <option value={1000}>库存 ≥ 1,000</option>
            <option value={10000}>库存 ≥ 10,000</option>
          </select>

          <label className="flex items-center gap-1 text-[#bbb] cursor-pointer">
            <input type="checkbox" checked={inStockOnly} onChange={(e) => setInStockOnly(e.target.checked)} className="accent-emerald-500" />
            仅看现货
          </label>
          <label className="flex items-center gap-1 text-[#bbb] cursor-pointer">
            <input type="checkbox" checked={smtOnly} onChange={(e) => setSmtOnly(e.target.checked)} className="accent-[#007acc]" />
            可SMT贴片
          </label>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-1">
            {QUICK_QUERIES.map((q) => (
              <button
                key={q}
                onClick={() => { setQuery(q); runSearch(q) }}
                className="px-1.5 py-0.5 rounded bg-[#27272e] hover:bg-[#34343e] border border-[#383842] text-[10px] text-[#ccc]"
              >
                {q}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {result && (
              <span className={`px-2 py-0.5 rounded text-[10px] flex items-center gap-1 ${result.online ? 'bg-emerald-900/50 text-emerald-300 border border-emerald-700/60' : 'bg-amber-900/40 text-amber-300 border border-amber-700/50'}`}>
                {result.online ? <Wifi size={10} /> : <WifiOff size={10} />}
                {result.online ? `实时在线 · ${result.source_used} · 命中 ${result.total} 款` : `离线缓存 · ${result.count} 款`}
              </span>
            )}
          </div>
        </div>

        <div className="flex items-center gap-2 px-2 py-1 rounded bg-[#161a20] border border-[#2d3a4b]">
          <span className="text-[#9cdcfe] shrink-0">选型应用目标：</span>
          <select
            value={targetSlotId}
            onChange={(e) => onTargetSlotChange(e.target.value)}
            className="flex-1 max-w-md px-2 py-0.5 rounded bg-[#121215] border border-[#3a3a44] outline-none text-[#eee]"
          >
            <option value="">作为新器件追加到 BOM 末尾</option>
            {slots.map((s) => (
              <option key={s.slot_id} value={s.slot_id}>
                槽位 {s.designator} — {s.role} (当前: {s.selected_lcsc})
              </option>
            ))}
          </select>
          <button onClick={() => runSearch()} className="text-[#9cdcfe] hover:underline flex items-center gap-1 shrink-0">
            <RefreshCw size={10} /> 应用筛选刷新
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-auto min-h-0">
        {loading && !items.length ? (
          <div className="h-full flex items-center justify-center text-[#999] gap-2">
            <Loader2 size={16} className="animate-spin text-[#007acc]" /> 正在实时检索立创商城 / 嘉立创 SMT 元器件库…
          </div>
        ) : !items.length ? (
          <div className="h-full flex items-center justify-center text-[#777]">
            未检索到匹配器件，请放宽封装/品牌/库类型筛选条件或更换关键词。
          </div>
        ) : (
          <table className="w-full text-[11px] border-collapse">
            <thead className="sticky top-0 bg-[#252528] text-[#bbb] z-10">
              <tr className="border-b border-[#3a3a40]">
                <th className="py-1.5 px-2 text-left w-48">型号 / 品牌 / 参数摘要</th>
                <th className="py-1.5 px-2 text-left w-24">立创编号</th>
                <th className="py-1.5 px-2 text-left w-28">封装 / 分类</th>
                <th className="py-1.5 px-2 text-center w-20">库属性</th>
                <th className="py-1.5 px-2 text-right w-20">实时库存</th>
                <th className="py-1.5 px-2 text-left w-36">人民币阶梯价</th>
                <th className="py-1.5 px-2 text-center w-20">资料</th>
                <th className="py-1.5 px-2 text-right w-44">操作</th>
              </tr>
            </thead>
            <tbody>
              {items.map((it) => {
                const stock = Number(it.stock || 0)
                const stockCls = stock >= 1000 ? 'text-emerald-300' : stock > 0 ? 'text-amber-300' : 'text-rose-400'
                const tiers: any[] = it.tier_prices || []
                return (
                  <tr key={it.lcsc} className="border-b border-[#2b2b30] hover:bg-[#232329]">
                    <td className="py-1.5 px-2">
                      <div className="font-mono font-semibold text-[#9cdcfe]">{it.mpn}</div>
                      <div className="text-[10px] text-[#bbb] truncate max-w-[230px]" title={it.summary}>{it.brand ? `${it.brand} · ` : ''}{it.summary}</div>
                      {Array.isArray(it.attributes) && it.attributes.length > 0 && (
                        <div className="text-[9.5px] text-[#777] truncate max-w-[230px]">
                          {it.attributes.slice(0, 3).map((a: any) => `${a.name}:${a.value}`).join(' | ')}
                        </div>
                      )}
                    </td>
                    <td className="py-1.5 px-2">
                      <button
                        onClick={() => { navigator.clipboard?.writeText(it.lcsc); onNotify(`已复制立创编号 ${it.lcsc}`) }}
                        className="font-mono text-[#dcdcaa] hover:underline flex items-center gap-1"
                        title="点击复制 C 编号"
                      >
                        {it.lcsc} <Copy size={10} />
                      </button>
                    </td>
                    <td className="py-1.5 px-2">
                      <div className="font-mono text-[#ccc]">{it.package}</div>
                      <div className="text-[9.5px] text-[#888] truncate max-w-[110px]">{it.category}</div>
                    </td>
                    <td className="py-1.5 px-2 text-center">
                      <span className={`px-1.5 py-0.5 rounded text-[9.5px] ${it.basic_lib ? 'bg-emerald-800/70 text-emerald-200' : it.preferred_lib ? 'bg-sky-800/70 text-sky-200' : 'bg-amber-800/60 text-amber-200'}`}>
                        {it.basic_lib ? '基础库' : it.preferred_lib ? '优选' : '扩展库'}
                      </span>
                    </td>
                    <td className={`py-1.5 px-2 text-right font-mono font-semibold ${stockCls}`}>
                      {stock > 0 ? fmtStock(stock) : (it.source === 'offline_cache' ? '—' : '0')}
                    </td>
                    <td className="py-1.5 px-2 font-mono text-[10px] text-[#e2c08d]">
                      {tiers.length > 0 ? (
                        <div className="flex flex-wrap gap-x-2">
                          {tiers.slice(0, 3).map((t, i) => (
                            <span key={i}>{t.min_qty}+:¥{Number(t.price_cny).toFixed(t.price_cny < 0.1 ? 4 : 2)}</span>
                          ))}
                        </div>
                      ) : (
                        <span>¥{Number(it.price_cny || 0).toFixed(2)}</span>
                      )}
                    </td>
                    <td className="py-1.5 px-2">
                      <div className="flex items-center justify-center gap-1.5">
                        {it.lcsc_url && (
                          <a href={it.lcsc_url} target="_blank" rel="noreferrer" className="text-[#4fc1ff] hover:underline flex items-center gap-0.5" title="在立创商城查看详情">
                            商城<ExternalLink size={9} />
                          </a>
                        )}
                        {it.datasheet_url && (
                          <a href={it.datasheet_url} target="_blank" rel="noreferrer" className="text-amber-300 hover:underline flex items-center gap-0.5" title="打开 Datasheet PDF">
                            <FileText size={10} />
                          </a>
                        )}
                      </div>
                    </td>
                    <td className="py-1.5 px-2">
                      <div className="flex items-center justify-end gap-1">
                        {targetSlot ? (
                          <>
                            <button onClick={() => onSelectPart(it, 'replace')} className="px-2 py-0.5 rounded bg-emerald-700 hover:bg-emerald-600 text-white flex items-center gap-0.5" title={`替换槽位 ${targetSlot.designator}`}>
                              <Repeat2 size={10} /> 替换 {targetSlot.designator}
                            </button>
                            <button onClick={() => onSelectPart(it, 'alt')} className="px-1.5 py-0.5 rounded bg-[#2e3540] hover:bg-[#3c4554] text-[#9cdcfe]" title="加入该槽位备选列表">
                              备选
                            </button>
                          </>
                        ) : (
                          <button onClick={() => onSelectPart(it, 'add')} className="px-2 py-0.5 rounded bg-[#007acc] hover:bg-[#1a8cd8] text-white flex items-center gap-0.5">
                            <Plus size={10} /> 加入 BOM
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        )}
      </div>
    </div>
  )
}
