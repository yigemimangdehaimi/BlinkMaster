import React, { useEffect, useState } from 'react'
import {
  Folder, FolderOpen, FileCode, ChevronRight, ChevronDown, Search, Bug, Cpu,
  Zap, CheckCircle2, AlertTriangle, Copy, Check, Wrench, PlugZap,
} from 'lucide-react'
import { SymbolItem, TreeNode, WorkspaceData } from '../types'

export type ActivityView = 'explorer' | 'search' | 'mcu' | 'eda_spice' | 'mcp' | 'env'

interface Props {
  view: ActivityView
  workspace: WorkspaceData | null
  symbols: SymbolItem[]
  envInfo: any
  aiToolsData: any
  defaultTreeMode?: 'keil' | 'physical'
  onOpenFile: (path: string, line?: number) => void
  onJumpLine: (line: number) => void
  onBuild: () => Promise<any>
  onFlash: () => Promise<any>
  onDecodeFault: () => Promise<any>
  onRunSpice: (circuit: string, r: number, c: number, l: number) => Promise<any>
  onCalcStackup: (id: string, w: number, g: number) => Promise<any>
  onAuditEda: () => Promise<any>
  onSearch: (q: string) => Promise<any[]>
}

const FileTreeView: React.FC<{ nodes: TreeNode[]; depth?: number; onOpen: (p: string) => void }> = ({ nodes, depth = 0, onOpen }) => {
  const [openMap, setOpenMap] = useState<Record<string, boolean>>({})
  return (
    <div>
      {nodes.map((n) => {
        const isOpen = openMap[n.path] !== false
        if (n.type === 'dir') {
          return (
            <div key={n.path}>
              <div
                onClick={() => setOpenMap((m) => ({ ...m, [n.path]: !isOpen }))}
                style={{ paddingLeft: 8 + depth * 12 }}
                className="flex items-center gap-1 py-0.5 pr-2 cursor-pointer hover:bg-[#2a2d2e] text-[#cccccc]"
              >
                {isOpen ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
                {isOpen ? <FolderOpen size={13} className="text-[#dcb67a]" /> : <Folder size={13} className="text-[#dcb67a]" />}
                <span className="truncate">{n.name}</span>
              </div>
              {isOpen && n.children && <FileTreeView nodes={n.children} depth={depth + 1} onOpen={onOpen} />}
            </div>
          )
        }
        return (
          <div
            key={n.path}
            onClick={() => onOpen(n.path)}
            style={{ paddingLeft: 22 + depth * 12 }}
            className="flex items-center gap-1.5 py-0.5 pr-2 cursor-pointer hover:bg-[#2a2d2e] text-[#cccccc]"
          >
            <FileCode size={13} className={n.ext === '.c' || n.ext === '.h' ? 'text-[#519aba]' : n.ext === '.ioc' || n.ext === '.uvprojx' ? 'text-[#f0a500]' : 'text-[#9d9d9d]'} />
            <span className="truncate">{n.name}</span>
          </div>
        )
      })}
    </div>
  )
}

export const LeftSidebar: React.FC<Props> = ({
  view, workspace, symbols, envInfo, aiToolsData, defaultTreeMode = 'keil',
  onOpenFile, onJumpLine, onBuild, onFlash, onDecodeFault, onRunSpice, onCalcStackup, onAuditEda, onSearch,
}) => {
  const [treeMode, setTreeMode] = useState<'keil' | 'physical'>(defaultTreeMode)
  useEffect(() => {
    setTreeMode(defaultTreeMode)
  }, [defaultTreeMode])
  const [searchQ, setSearchQ] = useState('')
  const [searchHits, setSearchHits] = useState<any[]>([])
  const [mcuOut, setMcuOut] = useState<any>(null)
  const [buildMem, setBuildMem] = useState<any>(null)
  const [flashSteps, setFlashSteps] = useState<any[]>([])
  const [watchData, setWatchData] = useState<Record<string, number>>({})
  const [watchVar, setWatchVar] = useState('g_speed_pid.kp')
  const [watchVal, setWatchVal] = useState('1.85')
  const [svdPer, setSvdPer] = useState('USART1')
  const [svdReg, setSvdReg] = useState('CR1')
  const [svdHex, setSvdHex] = useState('0x0000200C')
  const [svdOut, setSvdOut] = useState<any>(null)
  const [spiceOut, setSpiceOut] = useState<any>(null)
  const [sweepOut, setSweepOut] = useState<any>(null)
  const [edaStatus, setEdaStatus] = useState<any>(null)
  const [bridgeOut, setBridgeOut] = useState<any>(null)
  const [stackupOut, setStackupOut] = useState<any>(null)
  const [edaOut, setEdaOut] = useState<any>(null)
  const [circuit, setCircuit] = useState('rc_step')
  const [rOhm, setROhm] = useState(1000)
  const [cUf, setCUf] = useState(1.0)
  const [lUh, setLUh] = useState(10.0)
  const [stackupId, setStackupId] = useState('JLC04161H-7628')
  const [traceW, setTraceW] = useState(0.35)
  const [traceG, setTraceG] = useState(0.20)
  const [copied, setCopied] = useState(false)
  const [mcpMode, setMcpMode] = useState<'http' | 'stdio'>('http')

  const copyMcp = () => {
    const obj = mcpMode === 'http' ? aiToolsData?.mcp_config : aiToolsData?.mcp_stdio_config
    const txt = JSON.stringify(obj || {}, null, 2)
    navigator.clipboard?.writeText(txt)
    setCopied(true)
    setTimeout(() => setCopied(false), 1800)
  }

  return (
    <div className="h-full w-full flex flex-col bg-[#252526] border-r border-[#333337] text-xs overflow-hidden">
      {view === 'explorer' && (
        <>
          <div className="px-3 py-2 text-[11px] uppercase tracking-wider text-[#bbbbbb] font-semibold flex items-center justify-between border-b border-[#333337]">
            <span>工程资源管理器</span>
            <div className="flex rounded overflow-hidden border border-[#3c3c3c]">
              <button
                onClick={() => setTreeMode('keil')}
                className={`px-1.5 py-0.5 text-[10px] ${treeMode === 'keil' ? 'bg-[#007acc] text-white' : 'bg-[#1e1e1e] text-[#aaa]'}`}
              >
                Keil分组
              </button>
              <button
                onClick={() => setTreeMode('physical')}
                className={`px-1.5 py-0.5 text-[10px] ${treeMode === 'physical' ? 'bg-[#007acc] text-white' : 'bg-[#1e1e1e] text-[#aaa]'}`}
              >
                物理树
              </button>
            </div>
          </div>
          <div className="px-3 py-1.5 bg-[#1f1f22] text-[11px] text-[#dcb67a] border-b border-[#333337] truncate">
            🎯 {workspace?.target_name || '加载中…'} ({workspace?.mcu_name})
          </div>
          <div className="flex-1 overflow-y-auto py-1">
            {workspace && (
              <FileTreeView nodes={treeMode === 'keil' ? workspace.keil_tree : workspace.physical_tree} onOpen={(p) => onOpenFile(p)} />
            )}
          </div>
          <div className="border-t border-[#333337] max-h-[38%] flex flex-col">
            <div className="px-3 py-1 text-[10px] uppercase tracking-wider text-[#bbbbbb] bg-[#2a2d2e] font-semibold">
              C/C++ 符号大纲 (tree-sitter) · {symbols.length}
            </div>
            <div className="overflow-y-auto py-1">
              {symbols.length === 0 ? (
                <div className="px-3 py-1 text-[#777]">打开 .c/.h 文件查看函数与结构体</div>
              ) : (
                symbols.map((s, idx) => (
                  <div
                    key={`${s.name}-${idx}`}
                    onClick={() => onJumpLine(s.line)}
                    className="flex items-center justify-between px-3 py-0.5 cursor-pointer hover:bg-[#2a2d2e]"
                  >
                    <span className="flex items-center gap-1.5 truncate">
                      <span className={`text-[10px] font-bold ${s.kind === 'isr' ? 'text-rose-400' : s.kind === 'struct' ? 'text-amber-300' : 'text-sky-400'}`}>
                        {s.kind === 'isr' ? '⚡' : s.kind === 'struct' ? 'S' : s.kind === 'macro' ? 'M' : '𝑓'}
                      </span>
                      <span className="truncate">{s.name}</span>
                    </span>
                    <span className="text-[#777] text-[10px]">:{s.line}</span>
                  </div>
                ))
              )}
            </div>
          </div>
        </>
      )}

      {view === 'search' && (
        <div className="p-2.5 flex flex-col h-full gap-2">
          <div className="text-[11px] font-semibold text-[#bbb] uppercase">全局代码搜索</div>
          <div className="flex gap-1">
            <input
              value={searchQ}
              onChange={(e) => setSearchQ(e.target.value)}
              onKeyDown={async (e) => e.key === 'Enter' && setSearchHits(await onSearch(searchQ))}
              placeholder="输入函数/寄存器名，如 PID_Init"
              className="flex-1 px-2 py-1 rounded bg-[#1e1e1e] border border-[#3c3c3c] outline-none focus:border-[#007acc]"
            />
            <button onClick={async () => setSearchHits(await onSearch(searchQ))} className="px-2 rounded bg-[#007acc] text-white">
              <Search size={13} />
            </button>
          </div>
          <div className="flex-1 overflow-y-auto space-y-1">
            {searchHits.map((h, i) => (
              <div key={i} onClick={() => onOpenFile(h.path, h.line)} className="p-1.5 rounded bg-[#1e1e1e] hover:bg-[#2f3236] cursor-pointer">
                <div className="text-[#4fc1ff] text-[11px] truncate">{h.path}:{h.line}</div>
                <div className="text-[#ccc] truncate font-mono text-[10px]">{h.preview}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {view === 'mcu' && (
        <div className="p-2.5 space-y-2.5 overflow-y-auto">
          <div className="text-[11px] font-semibold text-[#bbb] uppercase flex items-center gap-1.5"><Cpu size={13} /> Run &amp; Debug / 烧录 / 监控</div>
          <div className="grid grid-cols-2 gap-1.5">
            <button
              onClick={async () => {
                const res = await onBuild()
                setMcuOut(res)
                if (res?.memory) setBuildMem(res.memory)
              }}
              className="py-1.5 rounded bg-[#007acc] hover:bg-[#1a8cd8] text-white font-medium"
            >
              编译 &amp; ELF
            </button>
            <button
              onClick={async () => {
                const res = await onFlash()
                setMcuOut(res)
                setFlashSteps(res?.steps || [])
              }}
              className="py-1.5 rounded bg-emerald-700 hover:bg-emerald-600 text-white font-medium"
            >
              IPC让权烧录
            </button>
          </div>
          <button onClick={async () => setMcuOut(await onDecodeFault())} className="w-full py-1.5 rounded bg-rose-700 hover:bg-rose-600 text-white font-medium flex items-center justify-center gap-1">
            <Bug size={13} /> 解码 HardFault 并定位源码
          </button>

          {buildMem && (
            <div className="p-2 rounded bg-[#1e1e1e] border border-[#333337] space-y-1.5 text-[10px]">
              <div>
                <div className="flex justify-between"><span>Flash 占用</span><span className="font-mono text-[#4fc1ff]">{buildMem.flash_used_bytes} B ({buildMem.flash_pct}%)</span></div>
                <div className="h-1.5 bg-[#2d2d30] rounded overflow-hidden mt-0.5"><div className="h-full bg-[#007acc]" style={{ width: `${Math.min(100, Math.max(2, buildMem.flash_pct))}%` }} /></div>
              </div>
              <div>
                <div className="flex justify-between"><span>RAM 占用</span><span className="font-mono text-emerald-300">{buildMem.ram_used_bytes} B ({buildMem.ram_pct}%)</span></div>
                <div className="h-1.5 bg-[#2d2d30] rounded overflow-hidden mt-0.5"><div className="h-full bg-emerald-500" style={{ width: `${Math.min(100, Math.max(2, buildMem.ram_pct))}%` }} /></div>
              </div>
            </div>
          )}

          {flashSteps.length > 0 && (
            <div className="p-2 rounded bg-[#1e1e1e] border border-[#333337] space-y-1 text-[10px]">
              <div className="flex justify-between font-semibold text-emerald-300">
                <span>烧录进度</span>
                <span>{flashSteps[flashSteps.length - 1]?.pct ?? 0}%</span>
              </div>
              <div className="h-1.5 bg-[#2d2d30] rounded overflow-hidden">
                <div className="h-full bg-emerald-500" style={{ width: `${flashSteps[flashSteps.length - 1]?.pct ?? 0}%` }} />
              </div>
              {flashSteps.map((st, idx) => (
                <div key={idx} className="text-[#aaa] truncate">{st.pct}% · {st.detail}</div>
              ))}
            </div>
          )}

          {/* Live Watch */}
          <div className="p-2 rounded bg-[#1e1e1e] border border-[#333337] space-y-1.5">
            <div className="flex items-center justify-between">
              <span className="text-[10.5px] font-semibold text-[#ffd23f]">Live Watch 无停机监控</span>
              <button
                onClick={async () => {
                  const res = await fetch('/api/v1/mcu/live_watch', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action: 'sample', samples_count: 5 }) }).then((r) => r.json())
                  if (res?.latest) setWatchData(res.latest)
                }}
                className="px-1.5 py-0.5 rounded bg-[#007acc] text-white text-[10px]"
              >
                刷新采样
              </button>
            </div>
            {Object.keys(watchData).length > 0 && (
              <div className="space-y-0.5 font-mono text-[10px]">
                {Object.entries(watchData).map(([k, v]) => (
                  <div key={k} className="flex justify-between px-1 py-0.5 rounded bg-[#141416]">
                    <span className="text-[#9cdcfe] truncate">{k}</span>
                    <span className="text-emerald-300">{String(v)}</span>
                  </div>
                ))}
              </div>
            )}
            <div className="flex gap-1 pt-0.5">
              <select value={watchVar} onChange={(e) => setWatchVar(e.target.value)} className="flex-1 min-w-0 px-1 py-0.5 rounded bg-[#252526] border border-[#3c3c3c] text-[10px]">
                <option value="g_speed_pid.kp">kp</option>
                <option value="g_speed_pid.ki">ki</option>
                <option value="g_speed_pid.kd">kd</option>
                <option value="g_speed_pid.target_rpm">target_rpm</option>
              </select>
              <input value={watchVal} onChange={(e) => setWatchVal(e.target.value)} className="w-14 px-1 py-0.5 rounded bg-[#252526] border border-[#3c3c3c] text-[10px] font-mono" />
              <button
                onClick={async () => {
                  const res = await fetch('/api/v1/mcu/live_watch', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action: 'write', var_name: watchVar, value: Number(watchVal) }) }).then((r) => r.json())
                  if (res?.latest) setWatchData(res.latest)
                  setMcuOut(res)
                }}
                className="px-1.5 rounded bg-amber-700 hover:bg-amber-600 text-white text-[10px] shrink-0"
              >
                写入
              </button>
            </div>
          </div>

          {/* CMSIS-SVD Decoder */}
          <div className="p-2 rounded bg-[#1e1e1e] border border-[#333337] space-y-1.5">
            <div className="text-[10.5px] font-semibold text-[#4fc1ff]">CMSIS-SVD 寄存器位域解码</div>
            <div className="grid grid-cols-3 gap-1">
              <select value={svdPer} onChange={(e) => setSvdPer(e.target.value)} className="px-1 py-0.5 rounded bg-[#252526] border border-[#3c3c3c] text-[10px]">
                {['SCB', 'TIM1', 'USART1', 'ADC1', 'CAN1', 'I2C1'].map((p) => <option key={p} value={p}>{p}</option>)}
              </select>
              <input value={svdReg} onChange={(e) => setSvdReg(e.target.value)} className="px-1 py-0.5 rounded bg-[#252526] border border-[#3c3c3c] text-[10px] font-mono" placeholder="CR1" />
              <input value={svdHex} onChange={(e) => setSvdHex(e.target.value)} className="px-1 py-0.5 rounded bg-[#252526] border border-[#3c3c3c] text-[10px] font-mono" placeholder="0x200C" />
            </div>
            <button
              onClick={async () => {
                const res = await fetch('/api/v1/mcu/svd', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ peripheral: svdPer, register: svdReg, hex_value: svdHex }) }).then((r) => r.json())
                setSvdOut(res)
              }}
              className="w-full py-1 rounded bg-[#333337] hover:bg-[#007acc] text-white text-[10.5px]"
            >
              解码位域
            </button>
            {svdOut?.fields && (
              <div className="space-y-0.5 max-h-40 overflow-y-auto text-[9.5px]">
                {svdOut.fields.map((f: any) => (
                  <div key={f.name} className={`px-1.5 py-0.5 rounded flex justify-between gap-1 ${f.active ? 'bg-emerald-950/60 text-emerald-300' : 'bg-[#141416] text-[#777]'}`}>
                    <span className="font-mono shrink-0">{f.bit_range} {f.name}={f.value}</span>
                    <span className="truncate">{f.description}</span>
                  </div>
                ))}
              </div>
            )}
          </div>

          {mcuOut && (
            <pre className="p-2 rounded bg-[#1e1e1e] border border-[#3c3c3c] text-[10px] whitespace-pre-wrap break-all text-[#d4d4d4] max-h-40 overflow-y-auto">
              {JSON.stringify(mcuOut, null, 2)}
            </pre>
          )}
        </div>
      )}

      {view === 'eda_spice' && (
        <div className="p-2.5 space-y-3 overflow-y-auto">
          <div className="text-[11px] font-semibold text-[#bbb] uppercase flex items-center gap-1.5"><Zap size={13} /> libngspice-0.dll 真实电路仿真</div>
          <div className="space-y-1.5 bg-[#1e1e1e] p-2 rounded border border-[#333337]">
            <select value={circuit} onChange={(e) => setCircuit(e.target.value)} className="w-full px-1.5 py-1 rounded bg-[#252526] border border-[#3c3c3c]">
              <option value="rc_step">3.3V RC 阶跃响应</option>
              <option value="buck_lc">12V Buck LC 滤波瞬态</option>
            </select>
            <div className="grid grid-cols-3 gap-1">
              <label className="text-[10px] text-[#999]">R(Ω)<input type="number" value={rOhm} onChange={(e) => setROhm(Number(e.target.value))} className="w-full px-1 py-0.5 bg-[#252526] border border-[#3c3c3c] rounded text-[#eee]" /></label>
              <label className="text-[10px] text-[#999]">C(μF)<input type="number" value={cUf} onChange={(e) => setCUf(Number(e.target.value))} className="w-full px-1 py-0.5 bg-[#252526] border border-[#3c3c3c] rounded text-[#eee]" /></label>
              <label className="text-[10px] text-[#999]">L(μH)<input type="number" value={lUh} onChange={(e) => setLUh(Number(e.target.value))} className="w-full px-1 py-0.5 bg-[#252526] border border-[#3c3c3c] rounded text-[#eee]" /></label>
            </div>
            <div className="grid grid-cols-2 gap-1">
              <button onClick={async () => setSpiceOut(await onRunSpice(circuit, rOhm, cUf, lUh))} className="py-1 rounded bg-[#007acc] text-white font-medium">单次仿真</button>
              <button
                onClick={async () => {
                  const res = await fetch('/api/v1/sim/spice_sweep', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ circuit, sweep_param: 'c_uf', r_ohm: rOhm, c_uf: cUf, l_uh: lUh }),
                  }).then((r) => r.json())
                  setSweepOut(res)
                }}
                className="py-1 rounded bg-emerald-700 hover:bg-emerald-600 text-white font-medium"
              >
                批量 Sweep
              </button>
            </div>
            {spiceOut?.metrics && (
              <div className="text-[10.5px] text-emerald-300 space-y-0.5 pt-1">
                <div>引擎: {spiceOut.engine}</div>
                <div>V(1τ): <b>{spiceOut.metrics.v_1tau} V</b>｜稳态: {spiceOut.metrics.v_final} V｜纹波: {spiceOut.metrics.v_ripple_p2p} V</div>
              </div>
            )}
            {sweepOut?.runs && (
              <div className="space-y-1 pt-1 border-t border-[#333337]">
                <div className="text-[10px] text-[#ffd23f]">最优 {sweepOut.sweep_param}={sweepOut.recommended_value}（{sweepOut.recommended_reason}）</div>
                {sweepOut.plot_url && <img src={sweepOut.plot_url} alt="SPICE Sweep" className="w-full rounded border border-[#333]" />}
              </div>
            )}
          </div>

          <div className="space-y-1.5 bg-[#1e1e1e] p-2 rounded border border-[#333337]">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold text-[#4fc1ff]">外部 EDA 双向 AI 桥</span>
              <button
                onClick={async () => setEdaStatus(await fetch('/api/v1/eda/status').then((r) => r.json()))}
                className="text-[10px] text-[#4fc1ff] hover:underline"
              >
                刷新状态
              </button>
            </div>
            {edaStatus && (
              <div className="text-[9.5px] space-y-0.5 text-[#ccc]">
                <div className="flex justify-between"><span>嘉立创 EDA Pro WS</span><span className={edaStatus.jlceda?.ws_connected ? 'text-emerald-400' : 'text-amber-300'}>{edaStatus.jlceda?.ws_connected ? '● 在线' : '待导入 .eext'}</span></div>
                <div className="flex justify-between"><span>Altium X2.exe</span><span className={edaStatus.altium?.x2_running ? 'text-emerald-400' : 'text-[#999]'}>{edaStatus.altium?.x2_running ? '● 运行中' : (edaStatus.altium?.installed ? '已安装未打开' : '未检出')}</span></div>
              </div>
            )}
            <div className="grid grid-cols-1 gap-1">
              <button
                onClick={() => window.open('/api/v1/eda/jlceda/eext', '_blank')}
                className="py-1 rounded bg-[#2d3b4e] hover:bg-[#3a4d66] text-[#9cdcfe] text-[10.5px]"
              >
                下载嘉立创 .eext 桥接插件
              </button>
              <button
                onClick={async () => setBridgeOut(await fetch('/api/v1/eda/bridge', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ target: 'jlceda', action: 'push_bom' }) }).then((r) => r.json()))}
                className="py-1 rounded bg-[#007acc] hover:bg-[#1a8cd8] text-white text-[10.5px]"
              >
                推送选型 BOM 至嘉立创 EDA
              </button>
              <button
                onClick={async () => setBridgeOut(await fetch('/api/v1/eda/bridge', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ target: 'altium', action: 'apply_stackup_rules', execute_live: false }) }).then((r) => r.json()))}
                className="py-1 rounded bg-[#333337] hover:bg-[#4a4a50] text-[#eee] text-[10.5px]"
              >
                生成 AD 阻抗与 BOM 脚本 (.pas)
              </button>
            </div>
            {bridgeOut && (
              <div className="text-[9.5px] p-1.5 rounded bg-[#141416] text-emerald-300 font-mono break-all">
                {bridgeOut.mode} · {bridgeOut.script_path || bridgeOut.payload_path || JSON.stringify(bridgeOut.result || {})}
              </div>
            )}
          </div>

          <div className="space-y-1.5 bg-[#1e1e1e] p-2 rounded border border-[#333337]">
            <div className="text-[11px] font-semibold text-[#ddd]">嘉立创标准叠层阻抗计算</div>
            <select value={stackupId} onChange={(e) => setStackupId(e.target.value)} className="w-full px-1.5 py-1 rounded bg-[#252526] border border-[#3c3c3c]">
              <option value="JLC04161H-7628">JLC04161H-7628 (4层 1.6mm)</option>
              <option value="JLC04161H-3313">JLC04161H-3313 (4层 1.6mm)</option>
              <option value="JLC0216-1.6mm">JLC0216 (2层 1.6mm)</option>
            </select>
            <div className="grid grid-cols-2 gap-1">
              <label className="text-[10px] text-[#999]">线宽(mm)<input type="number" step="0.01" value={traceW} onChange={(e) => setTraceW(Number(e.target.value))} className="w-full px-1 py-0.5 bg-[#252526] border border-[#3c3c3c] rounded text-[#eee]" /></label>
              <label className="text-[10px] text-[#999]">间距(mm)<input type="number" step="0.01" value={traceG} onChange={(e) => setTraceG(Number(e.target.value))} className="w-full px-1 py-0.5 bg-[#252526] border border-[#3c3c3c] rounded text-[#eee]" /></label>
            </div>
            <button onClick={async () => setStackupOut(await onCalcStackup(stackupId, traceW, traceG))} className="w-full py-1 rounded bg-[#333337] hover:bg-[#007acc] text-white">计算阻抗与温升</button>
            {stackupOut?.results && (
              <div className="text-[10.5px] text-amber-300 space-y-0.5 pt-1">
                <div>单端 Z0: <b>{stackupOut.results.single_ended_z0_ohm} Ω</b>｜差分 Zdiff: <b>{stackupOut.results.diff_zdiff_ohm} Ω</b></div>
                <div>温升: +{stackupOut.results.trace_temp_rise_c} °C｜L≈{stackupOut.results.parasitic_l_nh_per_cm} nH/cm</div>
              </div>
            )}
          </div>

          <div className="space-y-1.5 bg-[#1e1e1e] p-2 rounded border border-[#333337]">
            <button onClick={async () => setEdaOut(await onAuditEda())} className="w-full py-1 rounded bg-purple-700 hover:bg-purple-600 text-white font-medium">审查 .ioc ↔ 网表引脚防呆</button>
            {edaOut?.findings && (
              <div className="space-y-1 pt-1">
                {edaOut.findings.map((f: any, idx: number) => (
                  <div key={idx} className="p-1.5 rounded bg-[#2a1f1f] border border-rose-700/40 text-[10.5px]">
                    <div className="text-rose-300 font-semibold">{f.rule} ({f.net})</div>
                    <div className="text-[#ccc]">{f.detail}</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {view === 'mcp' && (
        <div className="p-2.5 space-y-2.5 overflow-y-auto">
          <div className="text-[11px] font-semibold text-[#bbb] uppercase flex items-center gap-1.5"><PlugZap size={13} /> AI 开放取数与 MCP 接口中心</div>
          <div className="p-2 rounded bg-[#1e1e1e] border border-[#333337] space-y-1.5">
            <div className="flex items-center justify-between gap-1">
              <div className="text-[10px] text-[#4fc1ff] truncate"><code>/mcp</code> · <code>/docs</code></div>
              <div className="flex rounded overflow-hidden border border-[#3c3c3c] shrink-0">
                <button
                  onClick={() => setMcpMode('http')}
                  className={`px-1.5 py-0.5 text-[9.5px] ${mcpMode === 'http' ? 'bg-[#007acc] text-white' : 'bg-[#141416] text-[#aaa]'}`}
                >
                  HTTP
                </button>
                <button
                  onClick={() => setMcpMode('stdio')}
                  className={`px-1.5 py-0.5 text-[9.5px] ${mcpMode === 'stdio' ? 'bg-[#007acc] text-white' : 'bg-[#141416] text-[#aaa]'}`}
                >
                  Stdio
                </button>
              </div>
            </div>
            <button onClick={copyMcp} className="w-full py-1 rounded bg-[#007acc] text-white flex items-center justify-center gap-1">
              {copied ? <><Check size={12} /> 已复制 {mcpMode.toUpperCase()} 配置</> : <><Copy size={12} /> 一键复制外部 MCP JSON</>}
            </button>
            <pre className="p-1.5 rounded bg-[#141416] text-[9.5px] text-[#b5cea8] overflow-x-auto">
              {JSON.stringify((mcpMode === 'http' ? aiToolsData?.mcp_config : aiToolsData?.mcp_stdio_config) || {}, null, 2)}
            </pre>
          </div>
          {Array.isArray(aiToolsData?.recent_calls) && aiToolsData.recent_calls.length > 0 && (
            <div className="space-y-1">
              <div className="text-[10.5px] font-semibold text-[#bbb]">最近 AI / MCP 调用 ({aiToolsData.recent_calls.length})</div>
              <div className="space-y-1 max-h-36 overflow-y-auto">
                {[...aiToolsData.recent_calls].reverse().slice(0, 8).map((rc: any, i: number) => (
                  <div key={i} className="px-1.5 py-1 rounded bg-[#1e1e1e] border border-[#2f2f34] text-[9.5px] font-mono">
                    <div className="flex justify-between gap-1">
                      <span className={rc.ok ? 'text-emerald-300 truncate' : 'text-rose-400 truncate'}>{rc.tool}</span>
                      <span className="text-[#777] shrink-0">{rc.source} · {rc.duration_ms}ms</span>
                    </div>
                    <div className="text-[#999] truncate">{rc.summary}</div>
                  </div>
                ))}
              </div>
            </div>
          )}
          <div className="text-[10.5px] font-semibold text-[#bbb]">已暴露 AI 工具 ({aiToolsData?.tools?.length || 0})</div>
          <div className="space-y-1">
            {(aiToolsData?.tools || []).map((t: any) => (
              <div key={t.name} className="p-1.5 rounded bg-[#1e1e1e] border border-[#2f2f34]">
                <div className="text-[#ffd23f] font-mono text-[10.5px]">{t.name}</div>
                <div className="text-[#999] text-[10px] leading-snug mt-0.5">{t.description}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {view === 'env' && (
        <div className="p-2.5 space-y-2 overflow-y-auto">
          <div className="text-[11px] font-semibold text-[#bbb] uppercase flex items-center gap-1.5"><Wrench size={13} /> 首启环境体检与工具链管家</div>
          {envInfo && (
            <>
              <div className="p-2 rounded bg-[#1e1e1e] border border-[#333337] text-[10.5px] space-y-1">
                <div className="flex items-center justify-between"><span>数据目录 ASCII</span><span className="text-emerald-400">{envInfo.data_dir_is_ascii ? '✓ 合规' : '⚠ 含中文'}</span></div>
                <div className="text-[#888] truncate">{envInfo.data_dir}</div>
                <div className="flex items-center justify-between"><span>WebView2 内核</span><span className="text-emerald-400">{envInfo.edge_webview2?.version}</span></div>
                <div className="flex items-center justify-between"><span>libngspice-0.dll</span><span className={envInfo.ngspice?.ok ? 'text-emerald-400' : 'text-rose-400'}>{envInfo.ngspice?.ok ? `✓ (${envInfo.ngspice.cm_count} .cm)` : '缺失'}</span></div>
                <div className="flex items-center justify-between"><span>STM32 本机工具</span><span className="text-emerald-400">{envInfo.summary?.stm32_ready}/{envInfo.summary?.stm32_total}</span></div>
                <div className="flex items-center justify-between"><span>Python 核心模块</span><span className="text-emerald-400">{envInfo.summary?.core_ready}/{envInfo.summary?.core_total}</span></div>
              </div>
              <div className="space-y-1">
                {Object.entries(envInfo.local_stm32 || {}).map(([k, v]: [string, any]) => (
                  <div key={k} className="flex items-center justify-between px-2 py-1 rounded bg-[#1e1e1e] text-[10.5px]">
                    <span className="truncate">{k}</span>
                    {v.ok ? <CheckCircle2 size={12} className="text-emerald-400 shrink-0" /> : <AlertTriangle size={12} className="text-amber-400 shrink-0" />}
                  </div>
                ))}
              </div>
              <div className="pt-1 text-[10.5px] font-semibold text-[#bbb]">可按需下载便携扩展包（无 CubeIDE 电脑）</div>
              <div className="space-y-1">
                {(envInfo.portable_packs || []).map((pk: any) => (
                  <div key={pk.id} className="p-1.5 rounded bg-[#1e1e1e] border border-[#333337] text-[10px]">
                    <div className="flex justify-between text-[#e0e0e0] font-medium"><span>{pk.id}</span><span>{pk.size_mb} MB</span></div>
                    <div className="text-[#888]">{pk.description}</div>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      )}
    </div>
  )
}
