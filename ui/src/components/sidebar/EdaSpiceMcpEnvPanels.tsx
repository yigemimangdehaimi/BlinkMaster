import React, { useState } from 'react'
import { AlertTriangle, Check, CheckCircle2, Copy, PlugZap, Wrench, Zap } from 'lucide-react'
import { simEdaApi } from '../../api/client'

export const EdaSpicePanel: React.FC<{
  onRunSpice: (circuit: string, r: number, c: number, l: number) => Promise<any>
  onCalcStackup: (id: string, w: number, g: number) => Promise<any>
  onAuditEda: () => Promise<any>
}> = ({ onRunSpice, onCalcStackup, onAuditEda }) => {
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

  return (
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
          <button onClick={async () => setSweepOut(await simEdaApi.runSpiceSweep({ circuit, sweep_param: 'c_uf', r_ohm: rOhm, c_uf: cUf, l_uh: lUh }))} className="py-1 rounded bg-emerald-700 hover:bg-emerald-600 text-white font-medium">批量 Sweep</button>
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
          <button onClick={async () => setEdaStatus(await simEdaApi.getEdaStatus())} className="text-[10px] text-[#4fc1ff] hover:underline">刷新状态</button>
        </div>
        {edaStatus && (
          <div className="text-[9.5px] space-y-0.5 text-[#ccc]">
            <div className="flex justify-between"><span>嘉立创 EDA Pro WS</span><span className={edaStatus.jlceda?.ws_connected ? 'text-emerald-400' : 'text-amber-300'}>{edaStatus.jlceda?.ws_connected ? '● 在线' : '待导入 .eext'}</span></div>
            <div className="flex justify-between"><span>Altium X2.exe</span><span className={edaStatus.altium?.x2_running ? 'text-emerald-400' : 'text-[#999]'}>{edaStatus.altium?.x2_running ? '● 运行中' : (edaStatus.altium?.installed ? '已安装未打开' : '未检出')}</span></div>
          </div>
        )}
        <div className="grid grid-cols-1 gap-1">
          <button onClick={() => window.open('/api/v1/eda/jlceda/eext', '_blank')} className="py-1 rounded bg-[#2d3b4e] hover:bg-[#3a4d66] text-[#9cdcfe] text-[10.5px]">下载嘉立创 .eext 桥接插件</button>
          <button onClick={async () => setBridgeOut(await simEdaApi.callBridge({ target: 'jlceda', action: 'push_bom' }))} className="py-1 rounded bg-[#007acc] hover:bg-[#1a8cd8] text-white text-[10.5px]">推送选型 BOM 至嘉立创 EDA</button>
          <button onClick={async () => setBridgeOut(await simEdaApi.callBridge({ target: 'altium', action: 'apply_stackup_rules', execute_live: false }))} className="py-1 rounded bg-[#333337] hover:bg-[#4a4a50] text-[#eee] text-[10.5px]">生成 AD 阻抗与 BOM 脚本 (.pas)</button>
        </div>
        {bridgeOut && <div className="text-[9.5px] p-1.5 rounded bg-[#141416] text-emerald-300 font-mono break-all">{bridgeOut.mode} · {bridgeOut.script_path || bridgeOut.payload_path || JSON.stringify(bridgeOut.result || {})}</div>}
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
  )
}

export const McpPanel: React.FC<{ aiToolsData: any }> = ({ aiToolsData }) => {
  const [copied, setCopied] = useState(false)
  const [mcpMode, setMcpMode] = useState<'http' | 'stdio'>('http')
  const copyMcp = () => {
    navigator.clipboard?.writeText(JSON.stringify((mcpMode === 'http' ? aiToolsData?.mcp_config : aiToolsData?.mcp_stdio_config) || {}, null, 2))
    setCopied(true)
    setTimeout(() => setCopied(false), 1800)
  }

  return (
    <div className="p-2.5 space-y-2.5 overflow-y-auto">
      <div className="text-[11px] font-semibold text-[#bbb] uppercase flex items-center gap-1.5"><PlugZap size={13} /> AI 开放取数与 MCP 接口中心</div>
      <div className="p-2 rounded bg-[#1e1e1e] border border-[#333337] space-y-1.5">
        <div className="flex items-center justify-between gap-1">
          <div className="text-[10px] text-[#4fc1ff] truncate"><code>/mcp</code> · <code>/docs</code></div>
          <div className="flex rounded overflow-hidden border border-[#3c3c3c] shrink-0">
            <button onClick={() => setMcpMode('http')} className={`px-1.5 py-0.5 text-[9.5px] ${mcpMode === 'http' ? 'bg-[#007acc] text-white' : 'bg-[#141416] text-[#aaa]'}`}>HTTP</button>
            <button onClick={() => setMcpMode('stdio')} className={`px-1.5 py-0.5 text-[9.5px] ${mcpMode === 'stdio' ? 'bg-[#007acc] text-white' : 'bg-[#141416] text-[#aaa]'}`}>Stdio</button>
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
                <div className="flex justify-between gap-1"><span className={rc.ok ? 'text-emerald-300 truncate' : 'text-rose-400 truncate'}>{rc.tool}</span><span className="text-[#777] shrink-0">{rc.source} · {rc.duration_ms}ms</span></div>
                <div className="text-[#999] truncate">{rc.summary}</div>
              </div>
            ))}
          </div>
        </div>
      )}
      <div className="text-[10.5px] font-semibold text-[#bbb]">已暴露 AI 工具 ({aiToolsData?.tools?.length || 0})</div>
      <div className="space-y-1">
        {(aiToolsData?.tools || []).map((t: any) => (
          <div key={t.name} className="p-1.5 rounded bg-[#1e1e1e] border border-[#2f2f34]"><div className="text-[#ffd23f] font-mono text-[10.5px]">{t.name}</div><div className="text-[#999] text-[10px] leading-snug mt-0.5">{t.description}</div></div>
        ))}
      </div>
    </div>
  )
}

export const EnvDoctorPanel: React.FC<{ envInfo: any }> = ({ envInfo }) => (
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
)
