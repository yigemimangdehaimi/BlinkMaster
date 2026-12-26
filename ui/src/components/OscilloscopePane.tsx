import React, { useEffect, useRef, useState } from 'react'
import uPlot from 'uplot'
import { Activity, Zap, Send, OctagonX, Image as ImageIcon } from 'lucide-react'
import { CaptureResult, SerialSample } from '../types'

interface Props {
  samples: SerialSample[]
  serialStatus: any
  onCaptureAnalyze: (cmd?: string) => Promise<void>
  onSendCmd: (cmd: string) => Promise<void>
  onEstop: () => Promise<void>
  lastCapture: CaptureResult | null
  capturing: boolean
}

export const OscilloscopePane: React.FC<Props> = ({
  samples,
  serialStatus,
  onCaptureAnalyze,
  onSendCmd,
  onEstop,
  lastCapture,
  capturing,
}) => {
  const plotHostRef = useRef<HTMLDivElement | null>(null)
  const plotRef = useRef<uPlot | null>(null)
  const [cmdText, setCmdText] = useState('step 1400')
  const [showPlotModal, setShowPlotModal] = useState(false)

  useEffect(() => {
    if (!plotHostRef.current) return
    const opts: uPlot.Options = {
      width: Math.max(300, plotHostRef.current.clientWidth - 8),
      height: Math.max(120, plotHostRef.current.clientHeight - 8),
      scales: { x: { time: false } },
      axes: [
        { stroke: '#999', grid: { stroke: '#2c2c30', width: 1 }, values: (_u, vals) => vals.map((v) => `${v.toFixed(1)}s`) },
        { stroke: '#999', grid: { stroke: '#2c2c30', width: 1 } },
      ],
      series: [
        {},
        { label: 'target_rpm', stroke: '#4fc1ff', width: 1.5, dash: [5, 4] },
        { label: 'actual_rpm', stroke: '#ffd23f', width: 2 },
        { label: 'iq_amp(x20)', stroke: '#3fb950', width: 1.2 },
        { label: 'vbus_v(x20)', stroke: '#c084fc', width: 1.2 },
      ],
      legend: { show: true },
    }
    plotRef.current = new uPlot(opts, [[0], [0], [0], [0], [0]], plotHostRef.current)

    const ro = new ResizeObserver(() => {
      if (plotRef.current && plotHostRef.current) {
        plotRef.current.setSize({
          width: Math.max(260, plotHostRef.current.clientWidth - 8),
          height: Math.max(110, plotHostRef.current.clientHeight - 8),
        })
      }
    })
    ro.observe(plotHostRef.current)
    return () => {
      ro.disconnect()
      plotRef.current?.destroy()
      plotRef.current = null
    }
  }, [])

  useEffect(() => {
    if (!plotRef.current || samples.length < 2) return
    const t0 = samples[0].ts
    const xs = samples.map((s) => s.ts - t0)
    const c0 = samples.map((s) => s.ch[0] ?? 0)
    const c1 = samples.map((s) => s.ch[1] ?? 0)
    const c2 = samples.map((s) => (s.ch[2] ?? 0) * 20)
    const c3 = samples.map((s) => (s.ch[3] ?? 0) * 20)
    plotRef.current.setData([xs, c0, c1, c2, c3])
  }, [samples])

  const sr = lastCapture?.step_response

  return (
    <div className="flex flex-col h-full w-full bg-[#181818] text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2 px-2.5 py-1 bg-[#252526] border-b border-[#333337]">
        <div className="flex items-center gap-2">
          <Activity size={13} className="text-[#ffd23f]" />
          <span className="font-medium text-[#e0e0e0]">{serialStatus?.port || '未连接'}</span>
          <span className="text-[#888]">{serialStatus?.protocol || 'justfloat'}</span>
          <input
            value={cmdText}
            onChange={(e) => setCmdText(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && onSendCmd(cmdText)}
            className="w-28 px-1.5 py-0.5 rounded bg-[#1e1e1e] border border-[#3c3c3c] text-[#e0e0e0] outline-none focus:border-[#007acc]"
            placeholder="step 1400"
          />
          <button
            onClick={() => onSendCmd(cmdText)}
            className="flex items-center gap-1 px-2 py-0.5 rounded bg-[#333337] hover:bg-[#007acc] text-[#eee]"
          >
            <Send size={11} /> 发送
          </button>
        </div>

        <div className="flex items-center gap-2">
          <button
            disabled={capturing}
            onClick={() => onCaptureAnalyze(cmdText)}
            className="flex items-center gap-1 px-2.5 py-0.5 rounded bg-[#007acc] hover:bg-[#1a8cd8] disabled:opacity-50 text-white font-medium"
          >
            <Zap size={12} /> {capturing ? '抓取分析中…' : 'AI 激励抓数 + SciPy 分析'}
          </button>
          {lastCapture?.plot_url && (
            <button
              onClick={() => setShowPlotModal(true)}
              className="flex items-center gap-1 px-2 py-0.5 rounded bg-[#333337] hover:bg-[#45454a] text-[#4fc1ff]"
            >
              <ImageIcon size={12} /> 诊断图
            </button>
          )}
          <button
            onClick={onEstop}
            className="flex items-center gap-1 px-2 py-0.5 rounded bg-rose-700 hover:bg-rose-600 text-white font-medium"
          >
            <OctagonX size={12} /> 急停
          </button>
        </div>
      </div>

      {lastCapture?.ok && (
        <div className="flex flex-wrap items-center gap-4 px-3 py-1 bg-[#1b2229] border-b border-[#2c3a47] text-[11px]">
          <span className="text-[#4fc1ff]">捕获 {lastCapture.samples} 点 / {lastCapture.duration_ms}ms</span>
          <span>超调量: <b className="text-amber-300">{sr?.overshoot_pct ?? 0}%</b></span>
          <span>调节时间 Ts(±2%): <b className="text-emerald-300">{sr?.settling_time_2pct_ms ?? 0} ms</b></span>
          <span>稳态误差: <b className="text-[#e0e0e0]">{sr?.steady_state_error ?? 0} rpm</b></span>
          <span>FFT主频: <b className="text-purple-300">{lastCapture.fft?.dominant_freq_hz ?? 0} Hz</b></span>
        </div>
      )}

      <div ref={plotHostRef} className="flex-1 min-h-0 w-full px-1 py-1 overflow-hidden" />

      {showPlotModal && lastCapture?.plot_url && (
        <div className="fixed inset-0 z-50 bg-black/75 flex items-center justify-center p-6" onClick={() => setShowPlotModal(false)}>
          <div className="bg-[#252526] border border-[#3c3c3c] rounded-lg p-3 max-w-4xl w-full shadow-2xl" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between mb-2 text-xs">
              <span className="font-semibold text-[#e0e0e0]">SciPy + Matplotlib 诊断图 ({lastCapture.capture_id})</span>
              <button onClick={() => setShowPlotModal(false)} className="px-2 py-0.5 bg-[#3c3c3c] rounded hover:bg-[#505050]">关闭</button>
            </div>
            <img src={lastCapture.plot_url} alt="Telemetry Plot" className="w-full rounded border border-[#333]" />
          </div>
        </div>
      )}
    </div>
  )
}
