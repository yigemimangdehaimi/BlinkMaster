import React, { useState } from 'react'
import { Bug, Cpu } from 'lucide-react'
import { mcuApi } from '../../api/client'

export const McuDebugPanel: React.FC<{
  onBuild: () => Promise<any>
  onFlash: () => Promise<any>
  onDecodeFault: () => Promise<any>
}> = ({ onBuild, onFlash, onDecodeFault }) => {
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

  return (
    <div className="p-2.5 space-y-2.5 overflow-y-auto">
      <div className="text-[11px] font-semibold text-[#bbb] uppercase flex items-center gap-1.5">
        <Cpu size={13} /> Run &amp; Debug / 烧录 / 监控
      </div>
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
          <div className="flex justify-between font-semibold text-emerald-300"><span>烧录进度</span><span>{flashSteps[flashSteps.length - 1]?.pct ?? 0}%</span></div>
          <div className="h-1.5 bg-[#2d2d30] rounded overflow-hidden"><div className="h-full bg-emerald-500" style={{ width: `${flashSteps[flashSteps.length - 1]?.pct ?? 0}%` }} /></div>
          {flashSteps.map((st, idx) => <div key={idx} className="text-[#aaa] truncate">{st.pct}% · {st.detail}</div>)}
        </div>
      )}

      <div className="p-2 rounded bg-[#1e1e1e] border border-[#333337] space-y-1.5">
        <div className="flex items-center justify-between">
          <span className="text-[10.5px] font-semibold text-[#ffd23f]">Live Watch 无停机监控</span>
          <button
            onClick={async () => {
              const res = await mcuApi.liveWatch({ action: 'sample', samples_count: 5 })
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
              <div key={k} className="flex justify-between px-1 py-0.5 rounded bg-[#141416]"><span className="text-[#9cdcfe] truncate">{k}</span><span className="text-emerald-300">{String(v)}</span></div>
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
              const res = await mcuApi.liveWatch({ action: 'write', var_name: watchVar, value: Number(watchVal) })
              if (res?.latest) setWatchData(res.latest)
              setMcuOut(res)
            }}
            className="px-1.5 rounded bg-amber-700 hover:bg-amber-600 text-white text-[10px] shrink-0"
          >
            写入
          </button>
        </div>
      </div>

      <div className="p-2 rounded bg-[#1e1e1e] border border-[#333337] space-y-1.5">
        <div className="text-[10.5px] font-semibold text-[#4fc1ff]">CMSIS-SVD 寄存器位域解码</div>
        <div className="grid grid-cols-3 gap-1">
          <select value={svdPer} onChange={(e) => setSvdPer(e.target.value)} className="px-1 py-0.5 rounded bg-[#252526] border border-[#3c3c3c] text-[10px]">
            {['SCB', 'TIM1', 'USART1', 'ADC1', 'CAN1', 'I2C1'].map((p) => <option key={p} value={p}>{p}</option>)}
          </select>
          <input value={svdReg} onChange={(e) => setSvdReg(e.target.value)} className="px-1 py-0.5 rounded bg-[#252526] border border-[#3c3c3c] text-[10px] font-mono" placeholder="CR1" />
          <input value={svdHex} onChange={(e) => setSvdHex(e.target.value)} className="px-1 py-0.5 rounded bg-[#252526] border border-[#3c3c3c] text-[10px] font-mono" placeholder="0x200C" />
        </div>
        <button onClick={async () => setSvdOut(await mcuApi.inspectSvd(svdPer, svdReg, svdHex))} className="w-full py-1 rounded bg-[#333337] hover:bg-[#007acc] text-white text-[10.5px]">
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
  )
}
