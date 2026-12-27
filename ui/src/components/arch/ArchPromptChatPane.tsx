import React, { useState } from 'react'
import { History, Loader2, MessageSquarePlus, Send, Sparkles, Undo2 } from 'lucide-react'

export interface RefineMessage {
  role: 'user' | 'assistant'
  text: string
  llmUsed?: boolean
  ts: string
}

export interface ArchPreset {
  label: string
  text: string
  voltage: string
  layers: number
  stackupId: string
  interfaces: string[]
  features: string[]
  strategy: 'basic_first' | 'performance' | 'compact'
}

export const ARCH_PRESETS: ArchPreset[] = [
  {
    label: '24V FOC 无刷电调',
    text: '设计一块 24V 15A 带 CAN、RS485 与 Type-C 串口调试的无刷电机 FOC 驱动板，优先嘉立创 SMT 基础库',
    voltage: '24V',
    layers: 4,
    stackupId: 'JLC04161H-7628',
    interfaces: ['CAN', 'RS485', 'USB', 'I2C'],
    features: ['EEPROM'],
    strategy: 'basic_first',
  },
  {
    label: '工业 RS485/CAN 网关',
    text: '设计一块 12V 供电的工业 RS485 + CAN + I2C + 光耦隔离多总线传感器采集网关，带 Type-C 调试口',
    voltage: '12V',
    layers: 4,
    stackupId: 'JLC04161H-7628',
    interfaces: ['CAN', 'RS485', 'USB', 'I2C'],
    features: ['ISOLATION'],
    strategy: 'basic_first',
  },
  {
    label: '静音步进电机控制器',
    text: '设计一块 24V 供电基于 TMC2209 的静音步进电机控制板，带 Type-C 与 I2C 接口',
    voltage: '24V',
    layers: 2,
    stackupId: 'JLC0216-1.6mm',
    interfaces: ['USB', 'I2C'],
    features: ['EEPROM'],
    strategy: 'basic_first',
  },
  {
    label: 'ESP32-S3 物联网主板',
    text: '设计一块 5V Type-C 供电的 ESP32-S3 Wi-Fi/BLE 物联网无线主控板，带 SPI Flash 与 I2C OLED',
    voltage: '5V',
    layers: 4,
    stackupId: 'JLC04161H-3313',
    interfaces: ['USB', 'I2C', 'SPI'],
    features: ['SPI_FLASH', 'OLED'],
    strategy: 'compact',
  },
  {
    label: 'INA226 功率监测板',
    text: '设计一块 24V 高精度 INA226 I2C 电压电流功率监测板，带 Type-C 调试与掉电保存',
    voltage: '24V',
    layers: 2,
    stackupId: 'JLC0216-1.6mm',
    interfaces: ['USB', 'I2C'],
    features: ['EEPROM'],
    strategy: 'basic_first',
  },
  {
    label: '5V 最小系统开发板',
    text: '设计一块 5V Type-C 供电的 STM32 通用控制最小系统板，极致基础库降本',
    voltage: '5V',
    layers: 2,
    stackupId: 'JLC0216-1.6mm',
    interfaces: ['USB', 'I2C'],
    features: [],
    strategy: 'basic_first',
  },
]

const QUICK_CHIPS = [
  '+ 16MB SPI Flash',
  '+ 光耦隔离',
  '+ 24V TVS与防反',
  '换 F103 极致降本',
  '全部优先切基础库',
  '+ 8MHz 晶振',
  '+ AT24C02 EEPROM',
  '+ INA226 功率监控',
]

const ALL_IFACES = ['CAN', 'RS485', 'USB', 'I2C', 'SPI']
const ALL_FEATURES = [
  { id: 'SPI_FLASH', label: 'SPI Flash' },
  { id: 'EEPROM', label: 'EEPROM' },
  { id: 'OLED', label: 'OLED' },
  { id: 'ISOLATION', label: '光耦隔离' },
  { id: 'USB_FS', label: 'MCU原生USB' },
]

interface Props {
  reqText: string
  voltage: string
  stackupId: string
  interfaces: string[]
  features: string[]
  strategy: 'basic_first' | 'performance' | 'compact'
  useLlm: boolean
  busy: boolean
  refining: boolean
  hasSpec: boolean
  messages: RefineMessage[]
  canUndo: boolean
  onReqTextChange: (v: string) => void
  onVoltageChange: (v: string) => void
  onStackupChange: (stackupId: string, layers: number) => void
  onToggleIface: (name: string) => void
  onToggleFeature: (id: string) => void
  onStrategyChange: (s: 'basic_first' | 'performance' | 'compact') => void
  onUseLlmChange: (v: boolean) => void
  onApplyPreset: (p: ArchPreset) => void
  onDecompose: () => void
  onRefine: (instruction: string) => void
  onUndo: () => void
}

export const ArchPromptChatPane: React.FC<Props> = (p) => {
  const [chatInput, setChatInput] = useState('')

  const sendRefine = (text?: string) => {
    const clean = (text ?? chatInput).trim()
    if (!clean || p.refining) return
    p.onRefine(clean)
    if (!text) setChatInput('')
  }

  return (
    <div className="w-[330px] shrink-0 border-r border-[#333337] bg-[#1e1e20] flex flex-col min-h-0">
      <div className="flex-1 overflow-y-auto p-3 space-y-3 text-[11.5px]">
        <div>
          <div className="text-[10.5px] text-[#9cdcfe] font-semibold mb-1.5">场景模板（一键载入）</div>
          <div className="grid grid-cols-2 gap-1.5">
            {ARCH_PRESETS.map((pr) => (
              <button
                key={pr.label}
                onClick={() => p.onApplyPreset(pr)}
                className="px-2 py-1 rounded text-left text-[10.5px] bg-[#2a2a2e] hover:bg-[#35353c] border border-[#3a3a40] text-[#ddd] truncate"
                title={pr.text}
              >
                {pr.label}
              </button>
            ))}
          </div>
        </div>

        <div>
          <div className="text-[10.5px] text-[#bbb] mb-1">一句话硬件需求</div>
          <textarea
            value={p.reqText}
            onChange={(e) => p.onReqTextChange(e.target.value)}
            rows={3}
            className="w-full p-2 rounded bg-[#141416] border border-[#3c3c42] focus:border-[#007acc] outline-none text-[11.5px] leading-relaxed resize-none"
            placeholder="例如：24V 15A 带 CAN、RS485 与 Type-C 的 FOC 驱动板"
          />
        </div>

        <div className="grid grid-cols-2 gap-2">
          <div>
            <div className="text-[10.5px] text-[#999] mb-1">供电电压</div>
            <div className="flex gap-1">
              {['5V', '12V', '24V', '36V'].map((v) => (
                <button
                  key={v}
                  onClick={() => p.onVoltageChange(v)}
                  className={`flex-1 py-0.5 rounded text-[10.5px] border ${
                    p.voltage === v
                      ? 'bg-[#007acc] border-[#007acc] text-white'
                      : 'bg-[#252528] border-[#3c3c42] text-[#bbb] hover:bg-[#323236]'
                  }`}
                >
                  {v}
                </button>
              ))}
            </div>
          </div>

          <div>
            <div className="text-[10.5px] text-[#999] mb-1">选型策略</div>
            <select
              value={p.strategy}
              onChange={(e) => p.onStrategyChange(e.target.value as any)}
              className="w-full px-1.5 py-0.5 rounded bg-[#252528] border border-[#3c3c42] text-[11px] outline-none focus:border-[#007acc]"
            >
              <option value="basic_first">基础库降本优先</option>
              <option value="performance">高性能/车规优先</option>
              <option value="compact">紧凑小封装优先</option>
            </select>
          </div>
        </div>

        <div>
          <div className="text-[10.5px] text-[#999] mb-1">嘉立创叠层模板</div>
          <select
            value={p.stackupId}
            onChange={(e) => {
              const id = e.target.value
              p.onStackupChange(id, id.startsWith('JLC02') ? 2 : 4)
            }}
            className="w-full px-2 py-1 rounded bg-[#252528] border border-[#3c3c42] text-[11px] outline-none focus:border-[#007acc]"
          >
            <option value="JLC04161H-7628">4层 JLC04161H-7628 (推荐 50Ω/90Ω 阻抗)</option>
            <option value="JLC04161H-3313">4层 JLC04161H-3313 (薄介质/高速)</option>
            <option value="JLC0216-1.6mm">2层 JLC0216-1.6mm (低成本入门)</option>
          </select>
        </div>

        <div>
          <div className="text-[10.5px] text-[#999] mb-1">通信接口</div>
          <div className="flex flex-wrap gap-1">
            {ALL_IFACES.map((it) => (
              <button
                key={it}
                onClick={() => p.onToggleIface(it)}
                className={`px-2 py-0.5 rounded text-[10.5px] border ${
                  p.interfaces.includes(it)
                    ? 'bg-emerald-700/70 border-emerald-500 text-white'
                    : 'bg-[#252528] border-[#3c3c42] text-[#aaa]'
                }`}
              >
                {it}
              </button>
            ))}
          </div>
        </div>

        <div>
          <div className="text-[10.5px] text-[#999] mb-1">附加功能特性</div>
          <div className="flex flex-wrap gap-1">
            {ALL_FEATURES.map((f) => (
              <button
                key={f.id}
                onClick={() => p.onToggleFeature(f.id)}
                className={`px-2 py-0.5 rounded text-[10.5px] border ${
                  p.features.includes(f.id)
                    ? 'bg-sky-700/70 border-sky-500 text-white'
                    : 'bg-[#252528] border-[#3c3c42] text-[#aaa]'
                }`}
              >
                {f.label}
              </button>
            ))}
          </div>
        </div>

        <button
          onClick={p.onDecompose}
          disabled={p.busy}
          className="w-full py-1.5 rounded bg-[#007acc] hover:bg-[#1a8cd8] disabled:opacity-50 text-white font-medium flex items-center justify-center gap-1.5 text-[12px]"
        >
          {p.busy ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />}
          一键拆解并生成无冲突选型方案
        </button>

        <div className="pt-2 border-t border-[#333337] space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-[10.5px] font-semibold text-[#9cdcfe] flex items-center gap-1">
              <MessageSquarePlus size={12} /> 多轮对话式增量调优
            </span>
            <div className="flex items-center gap-2">
              {p.canUndo && (
                <button
                  onClick={p.onUndo}
                  className="text-[10px] text-amber-300 hover:underline flex items-center gap-0.5"
                  title="撤销上一轮修改"
                >
                  <Undo2 size={10} /> 撤销
                </button>
              )}
              <label className="flex items-center gap-1 text-[10px] text-[#aaa] cursor-pointer" title="若已配置中转站 API Key，同步调用 AI 增强建议（严格校验立创 C 编号）">
                <input type="checkbox" checked={p.useLlm} onChange={(e) => p.onUseLlmChange(e.target.checked)} className="accent-[#007acc]" />
                AI 增强
              </label>
            </div>
          </div>

          <div className="flex flex-wrap gap-1">
            {QUICK_CHIPS.map((chip) => (
              <button
                key={chip}
                disabled={!p.hasSpec || p.refining}
                onClick={() => sendRefine(chip)}
                className="px-1.5 py-0.5 rounded bg-[#27272c] hover:bg-[#34343c] disabled:opacity-40 border border-[#3a3a42] text-[10px] text-[#ccc]"
              >
                {chip}
              </button>
            ))}
          </div>

          {p.messages.length > 0 && (
            <div className="max-h-36 overflow-y-auto space-y-1.5 p-1.5 rounded bg-[#141416] border border-[#2f2f35]">
              {p.messages.map((m, i) => (
                <div
                  key={i}
                  className={`text-[10.5px] px-2 py-1 rounded leading-snug ${
                    m.role === 'user' ? 'bg-[#007acc]/25 text-[#cfe8ff] ml-4' : 'bg-[#252529] text-[#ddd] mr-2'
                  }`}
                >
                  <div className="flex items-center justify-between text-[9.5px] text-[#888] mb-0.5">
                    <span>{m.role === 'user' ? '你' : m.llmUsed ? '规则 + AI 架构师' : '确定性规则引擎'}</span>
                    <span>{m.ts}</span>
                  </div>
                  <div>{m.text}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="p-2 border-t border-[#333337] bg-[#19191c] flex gap-1.5">
        <input
          value={chatInput}
          disabled={!p.hasSpec || p.refining}
          onChange={(e) => setChatInput(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && sendRefine()}
          placeholder={p.hasSpec ? '输入迭代指令，如：加一片 W25Q128 或改 4 层…' : '请先点击上方「一键拆解」'}
          className="flex-1 px-2 py-1 rounded bg-[#141416] border border-[#3c3c42] focus:border-[#007acc] outline-none text-[11px] disabled:opacity-45"
        />
        <button
          disabled={!p.hasSpec || p.refining || !chatInput.trim()}
          onClick={() => sendRefine()}
          className="px-2.5 rounded bg-[#007acc] hover:bg-[#1a8cd8] disabled:opacity-40 text-white flex items-center gap-1"
        >
          {p.refining ? <Loader2 size={12} className="animate-spin" /> : <Send size={12} />}
        </button>
      </div>

      {p.canUndo && (
        <div className="px-2.5 py-1 bg-[#161618] border-t border-[#2c2c30] text-[10px] text-[#777] flex items-center gap-1">
          <History size={10} /> 支持多轮撤销，每次改动均自动重算 BOM 成本与引脚冲突
        </div>
      )}
    </div>
  )
}
