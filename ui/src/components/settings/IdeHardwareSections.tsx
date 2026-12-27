import React, { useState } from 'react'
import { CheckCircle2, RefreshCw } from 'lucide-react'
import { AppSettings, SettingsSectionId } from '../../types'
import { SETTINGS_INPUT_CLS, SettingRow } from './SettingWidgets'

interface Props {
  settings: AppSettings
  defaults: AppSettings
  envInfo: any
  section: SettingsSectionId
  isSearching: boolean
  showRow: (sec: SettingsSectionId, text: string, modified: boolean) => boolean
  saveField: (patch: any) => Promise<void>
  resetOne: (dotted: string) => Promise<void>
  onRefreshEnv: () => Promise<void>
  onNotify: (msg: string) => void
}

export const IdeHardwareSections: React.FC<Props> = ({
  settings, defaults, envInfo, section, isSearching, showRow, saveField, resetOne, onRefreshEnv, onNotify,
}) => {
  const [rescanning, setRescanning] = useState(false)

  return (
    <>
      {/* Editor */}
      {showRow('editor', 'editor.fontSize 字体大小 font size', settings.editor.fontSize !== defaults.editor.fontSize) && (
        <SettingRow sectionLabel="Editor" title="字体大小 (Font Size)" keyPath="editor.fontSize" description="实时更新所有已打开 Monaco 代码标签页与 Diff 对比窗口的字号（px）。" modified={settings.editor.fontSize !== defaults.editor.fontSize} onReset={() => resetOne('editor.fontSize')}>
          <input type="number" min={10} max={26} value={settings.editor.fontSize} onChange={(e) => saveField({ editor: { fontSize: Number(e.target.value) } })} className={`w-24 font-mono ${SETTINGS_INPUT_CLS}`} />
        </SettingRow>
      )}
      {showRow('editor', 'editor.fontFamily 字体 font family', settings.editor.fontFamily !== defaults.editor.fontFamily) && (
        <SettingRow sectionLabel="Editor" title="等宽字体 (Font Family)" keyPath="editor.fontFamily" description="推荐 Consolas、Cascadia Code 或 JetBrains Mono 等宽编程字体。" modified={settings.editor.fontFamily !== defaults.editor.fontFamily} onReset={() => resetOne('editor.fontFamily')}>
          <input value={settings.editor.fontFamily} onChange={(e) => saveField({ editor: { fontFamily: e.target.value } })} className={`w-full max-w-lg font-mono ${SETTINGS_INPUT_CLS}`} />
        </SettingRow>
      )}
      {showRow('editor', 'editor.tabSize 制表符宽度 tab size', settings.editor.tabSize !== defaults.editor.tabSize) && (
        <SettingRow sectionLabel="Editor" title="制表符宽度 (Tab Size)" keyPath="editor.tabSize" description="按 Tab 键插入或显示等效的空格数量。" modified={settings.editor.tabSize !== defaults.editor.tabSize} onReset={() => resetOne('editor.tabSize')}>
          <select value={settings.editor.tabSize} onChange={(e) => saveField({ editor: { tabSize: Number(e.target.value) } })} className={SETTINGS_INPUT_CLS}>
            {[2, 4, 8].map((n) => <option key={n} value={n}>{n} 空格</option>)}
          </select>
        </SettingRow>
      )}
      {showRow('editor', 'editor.wordWrap 自动换行 word wrap', settings.editor.wordWrap !== defaults.editor.wordWrap) && (
        <SettingRow sectionLabel="Editor" title="自动换行 (Word Wrap)" keyPath="editor.wordWrap" description="长行是否按视口宽度自动折行显示。" modified={settings.editor.wordWrap !== defaults.editor.wordWrap} onReset={() => resetOne('editor.wordWrap')}>
          <select value={settings.editor.wordWrap} onChange={(e) => saveField({ editor: { wordWrap: e.target.value } })} className={SETTINGS_INPUT_CLS}>
            <option value="off">off（不换行）</option>
            <option value="on">on（自动换行）</option>
          </select>
        </SettingRow>
      )}
      {showRow('editor', 'editor.minimap 缩略图 minimap', settings.editor.minimap !== defaults.editor.minimap) && (
        <SettingRow sectionLabel="Editor" title="显示代码缩略图 (Minimap)" keyPath="editor.minimap" description="在编辑器右侧渲染代码全局缩略导航条。" modified={settings.editor.minimap !== defaults.editor.minimap} onReset={() => resetOne('editor.minimap')}>
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input type="checkbox" checked={settings.editor.minimap} onChange={(e) => saveField({ editor: { minimap: e.target.checked } })} className="accent-[#007acc]" />
            <span className="text-[12px]">启用 Minimap</span>
          </label>
        </SettingRow>
      )}
      {showRow('editor', 'editor.lineNumbers 行号 line numbers', settings.editor.lineNumbers !== defaults.editor.lineNumbers) && (
        <SettingRow sectionLabel="Editor" title="行号显示模式 (Line Numbers)" keyPath="editor.lineNumbers" description="支持绝对行号、相对行号或隐藏行号。" modified={settings.editor.lineNumbers !== defaults.editor.lineNumbers} onReset={() => resetOne('editor.lineNumbers')}>
          <select value={settings.editor.lineNumbers} onChange={(e) => saveField({ editor: { lineNumbers: e.target.value } })} className={SETTINGS_INPUT_CLS}>
            <option value="on">on（标准行号）</option>
            <option value="relative">relative（相对行号）</option>
            <option value="off">off（隐藏）</option>
          </select>
        </SettingRow>
      )}
      {showRow('editor', 'editor.renderWhitespace 空白字符 whitespace', settings.editor.renderWhitespace !== defaults.editor.renderWhitespace) && (
        <SettingRow sectionLabel="Editor" title="空白字符渲染 (Render Whitespace)" keyPath="editor.renderWhitespace" description="控制空格与 Tab 指示符在代码中的可见性。" modified={settings.editor.renderWhitespace !== defaults.editor.renderWhitespace} onReset={() => resetOne('editor.renderWhitespace')}>
          <select value={settings.editor.renderWhitespace} onChange={(e) => saveField({ editor: { renderWhitespace: e.target.value } })} className={SETTINGS_INPUT_CLS}>
            <option value="selection">selection（仅选中区域）</option>
            <option value="all">all（全部显示）</option>
            <option value="none">none（隐藏）</option>
          </select>
        </SettingRow>
      )}
      {showRow('editor', 'editor.bracketPairColorization 彩虹括号 bracket', settings.editor.bracketPairColorization !== defaults.editor.bracketPairColorization) && (
        <SettingRow sectionLabel="Editor" title="括号对着色 (Bracket Pair Colorization)" keyPath="editor.bracketPairColorization" description="对嵌套的 C/C++ 大括号与圆括号进行分级着色。" modified={settings.editor.bracketPairColorization !== defaults.editor.bracketPairColorization} onReset={() => resetOne('editor.bracketPairColorization')}>
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input type="checkbox" checked={settings.editor.bracketPairColorization} onChange={(e) => saveField({ editor: { bracketPairColorization: e.target.checked } })} className="accent-[#007acc]" />
            <span className="text-[12px]">启用括号对着色</span>
          </label>
        </SettingRow>
      )}
      {showRow('editor', 'editor.showBreadcrumbs 面包屑 breadcrumbs', settings.editor.showBreadcrumbs !== defaults.editor.showBreadcrumbs) && (
        <SettingRow sectionLabel="Editor" title="显示路径与符号面包屑 (Breadcrumbs)" keyPath="editor.showBreadcrumbs" description="在编辑器顶部显示 文件路径 › 当前函数符号 导航条。" modified={settings.editor.showBreadcrumbs !== defaults.editor.showBreadcrumbs} onReset={() => resetOne('editor.showBreadcrumbs')}>
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input type="checkbox" checked={settings.editor.showBreadcrumbs} onChange={(e) => saveField({ editor: { showBreadcrumbs: e.target.checked } })} className="accent-[#007acc]" />
            <span className="text-[12px]">启用 Breadcrumbs 符号导航栏</span>
          </label>
        </SettingRow>
      )}
      {showRow('editor', 'editor.defaultEncoding 编码 gbk utf-8 encoding', settings.editor.defaultEncoding !== defaults.editor.defaultEncoding) && (
        <SettingRow sectionLabel="Editor" title="新建文件默认编码" keyPath="editor.defaultEncoding" description="已有 Keil/CubeIDE 文件始终按检测到的原编码无损回写。" modified={settings.editor.defaultEncoding !== defaults.editor.defaultEncoding} onReset={() => resetOne('editor.defaultEncoding')}>
          <select value={settings.editor.defaultEncoding} onChange={(e) => saveField({ editor: { defaultEncoding: e.target.value } })} className={SETTINGS_INPUT_CLS}>
            <option value="auto">auto（自动）</option>
            <option value="utf-8">UTF-8</option>
            <option value="gbk">GBK（Keil 兼容）</option>
          </select>
        </SettingRow>
      )}
      {showRow('editor', 'editor.createBackupSnapshots 快照 备份 bak snapshot', settings.editor.createBackupSnapshots !== defaults.editor.createBackupSnapshots) && (
        <SettingRow sectionLabel="Editor" title="保存前自动创建 .bak 快照" keyPath="editor.createBackupSnapshots" description="每次保存或接受 AI 补丁前留存时间戳备份以便回滚。" modified={settings.editor.createBackupSnapshots !== defaults.editor.createBackupSnapshots} onReset={() => resetOne('editor.createBackupSnapshots')}>
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input type="checkbox" checked={settings.editor.createBackupSnapshots} onChange={(e) => saveField({ editor: { createBackupSnapshots: e.target.checked } })} className="accent-[#007acc]" />
            <span className="text-[12px]">开启自动快照保护</span>
          </label>
        </SettingRow>
      )}
      {showRow('editor', 'editor.diffSideBySide 差异对比 diff side by side', settings.editor.diffSideBySide !== defaults.editor.diffSideBySide) && (
        <SettingRow sectionLabel="Editor" title="AI Diff 对比视图模式" keyPath="editor.diffSideBySide" description="选择并排双栏或单栏内联审阅 AI 代码补丁。" modified={settings.editor.diffSideBySide !== defaults.editor.diffSideBySide} onReset={() => resetOne('editor.diffSideBySide')}>
          <select value={settings.editor.diffSideBySide ? 'side' : 'inline'} onChange={(e) => saveField({ editor: { diffSideBySide: e.target.value === 'side' } })} className={SETTINGS_INPUT_CLS}>
            <option value="side">并排双栏对比 (Side-by-Side)</option>
            <option value="inline">内联单栏对比 (Inline)</option>
          </select>
        </SettingRow>
      )}

      {/* Workbench */}
      {showRow('workbench', 'workbench.defaultTreeMode 资源管理器树 keil physical', settings.workbench.defaultTreeMode !== defaults.workbench.defaultTreeMode) && (
        <SettingRow sectionLabel="Workbench" title="资源管理器默认视图" keyPath="workbench.defaultTreeMode" description="默认使用 Keil .uvprojx 虚拟分组视图还是磁盘物理目录树。" modified={settings.workbench.defaultTreeMode !== defaults.workbench.defaultTreeMode} onReset={() => resetOne('workbench.defaultTreeMode')}>
          <select value={settings.workbench.defaultTreeMode} onChange={(e) => saveField({ workbench: { defaultTreeMode: e.target.value } })} className={SETTINGS_INPUT_CLS}>
            <option value="keil">Keil 分组视图 (.uvprojx)</option>
            <option value="physical">物理目录树</option>
          </select>
        </SettingRow>
      )}
      {showRow('workbench', 'workbench.uiFontScale 缩放 scale zoom', settings.workbench.uiFontScale !== defaults.workbench.uiFontScale) && (
        <SettingRow sectionLabel="Workbench" title="界面字体缩放比例 (%)" keyPath="workbench.uiFontScale" description="微调全局工作台视觉缩放（85%–120%）。" modified={settings.workbench.uiFontScale !== defaults.workbench.uiFontScale} onReset={() => resetOne('workbench.uiFontScale')}>
          <div className="flex items-center gap-3">
            <input type="range" min={85} max={120} step={5} value={settings.workbench.uiFontScale} onChange={(e) => saveField({ workbench: { uiFontScale: Number(e.target.value) } })} className="w-48 accent-[#007acc]" />
            <span className="font-mono text-[12px] text-[#7ec4ff]">{settings.workbench.uiFontScale}%</span>
          </div>
        </SettingRow>
      )}
      {showRow('workbench', 'workbench.defaultBottomTab 底部面板 bottom panel tab', settings.workbench.defaultBottomTab !== defaults.workbench.defaultBottomTab) && (
        <SettingRow sectionLabel="Workbench" title="启动默认底部面板" keyPath="workbench.defaultBottomTab" description="打开工作台时默认聚焦的底部工具面板。" modified={settings.workbench.defaultBottomTab !== defaults.workbench.defaultBottomTab} onReset={() => resetOne('workbench.defaultBottomTab')}>
          <select value={settings.workbench.defaultBottomTab} onChange={(e) => saveField({ workbench: { defaultBottomTab: e.target.value } })} className={SETTINGS_INPUT_CLS}>
            <option value="scope">VOFA+ 实时示波器</option>
            <option value="terminal">终端 Terminal</option>
            <option value="serial">串口黑匣子</option>
            <option value="problems">问题与故障</option>
          </select>
        </SettingRow>
      )}
      {showRow('workbench', 'workbench.confirmAcceptAllPatches 批量接受 补丁 confirm', settings.workbench.confirmAcceptAllPatches !== defaults.workbench.confirmAcceptAllPatches) && (
        <SettingRow sectionLabel="Workbench" title="批量接受全部补丁前弹出二次确认" keyPath="workbench.confirmAcceptAllPatches" description="防止误点 Working Set 的「全部接受」一次性覆盖多个源码文件。" modified={settings.workbench.confirmAcceptAllPatches !== defaults.workbench.confirmAcceptAllPatches} onReset={() => resetOne('workbench.confirmAcceptAllPatches')}>
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input type="checkbox" checked={settings.workbench.confirmAcceptAllPatches} onChange={(e) => saveField({ workbench: { confirmAcceptAllPatches: e.target.checked } })} className="accent-[#007acc]" />
            <span className="text-[12px]">开启二次确认提示</span>
          </label>
        </SettingRow>
      )}
      {showRow('workbench', 'workbench.restoreLastWorkspace 恢复上次工程 restore workspace', settings.workbench.restoreLastWorkspace !== defaults.workbench.restoreLastWorkspace) && (
        <SettingRow sectionLabel="Workbench" title="偏好记住最近打开工程" keyPath="workbench.restoreLastWorkspace" description="在文件夹切换器中优先置顶显示最近使用的工程目录。" modified={settings.workbench.restoreLastWorkspace !== defaults.workbench.restoreLastWorkspace} onReset={() => resetOne('workbench.restoreLastWorkspace')}>
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input type="checkbox" checked={settings.workbench.restoreLastWorkspace} onChange={(e) => saveField({ workbench: { restoreLastWorkspace: e.target.checked } })} className="accent-[#007acc]" />
            <span className="text-[12px]">保留最近工程历史</span>
          </label>
        </SettingRow>
      )}

      {/* Serial */}
      {showRow('serial', 'serial.defaultBaudrate 波特率 baudrate', settings.serial.defaultBaudrate !== defaults.serial.defaultBaudrate) && (
        <SettingRow sectionLabel="Serial" title="默认串口波特率" keyPath="serial.defaultBaudrate" description="连接真实 USB-TTL / ST-Link VCP 时默认选用的波特率。" modified={settings.serial.defaultBaudrate !== defaults.serial.defaultBaudrate} onReset={() => resetOne('serial.defaultBaudrate')}>
          <select value={settings.serial.defaultBaudrate} onChange={(e) => saveField({ serial: { defaultBaudrate: Number(e.target.value) } })} className={`font-mono ${SETTINGS_INPUT_CLS}`}>
            {[115200, 230400, 460800, 921600, 1500000, 2000000].map((b) => <option key={b} value={b}>{b}</option>)}
          </select>
        </SettingRow>
      )}
      {showRow('serial', 'serial.defaultProtocol 协议 justfloat firewater', settings.serial.defaultProtocol !== defaults.serial.defaultProtocol) && (
        <SettingRow sectionLabel="Serial" title="默认遥测帧协议" keyPath="serial.defaultProtocol" description="JustFloat 为 VOFA+ 二进制浮点帧，FireWater 为文本 CSV 帧。" modified={settings.serial.defaultProtocol !== defaults.serial.defaultProtocol} onReset={() => resetOne('serial.defaultProtocol')}>
          <select value={settings.serial.defaultProtocol} onChange={(e) => saveField({ serial: { defaultProtocol: e.target.value } })} className={SETTINGS_INPUT_CLS}>
            <option value="justfloat">JustFloat (VOFA+ 二进制)</option>
            <option value="firewater">FireWater (文本 CSV)</option>
            <option value="raw">Raw (原始文本日志)</option>
            <option value="binary_struct">C Struct (自定义二进制结构体)</option>
          </select>
        </SettingRow>
      )}
      {showRow('serial', 'serial.scopeWindowPoints 示波器 缓冲 window points', settings.serial.scopeWindowPoints !== defaults.serial.scopeWindowPoints) && (
        <SettingRow sectionLabel="Serial" title="示波器实时窗口点数" keyPath="serial.scopeWindowPoints" description="控制底部 uPlot 实时曲线保留显示的历史采样点数（120–1500）。" modified={settings.serial.scopeWindowPoints !== defaults.serial.scopeWindowPoints} onReset={() => resetOne('serial.scopeWindowPoints')}>
          <input type="number" min={120} max={1500} step={60} value={settings.serial.scopeWindowPoints} onChange={(e) => saveField({ serial: { scopeWindowPoints: Number(e.target.value) } })} className={`w-28 font-mono ${SETTINGS_INPUT_CLS}`} />
        </SettingRow>
      )}
      {showRow('serial', 'serial.maxTargetRpmLimit 安全限幅 转速 rpm limit', settings.serial.maxTargetRpmLimit !== defaults.serial.maxTargetRpmLimit) && (
        <SettingRow sectionLabel="Serial" title="虚拟电机目标转速安全限幅 (RPM)" keyPath="serial.maxTargetRpmLimit" description="约束 step 阶跃激励的最大绝对值。" modified={settings.serial.maxTargetRpmLimit !== defaults.serial.maxTargetRpmLimit} onReset={() => resetOne('serial.maxTargetRpmLimit')}>
          <input type="number" min={100} max={20000} step={100} value={settings.serial.maxTargetRpmLimit} onChange={(e) => saveField({ serial: { maxTargetRpmLimit: Number(e.target.value) } })} className={`w-32 font-mono ${SETTINGS_INPUT_CLS}`} />
        </SettingRow>
      )}
      {showRow('serial', 'serial.udpForwardEnabled udp 镜像 转发 vofa plotjuggler', settings.serial.udpForwardEnabled !== defaults.serial.udpForwardEnabled || settings.serial.udpForwardPort !== defaults.serial.udpForwardPort) && (
        <SettingRow sectionLabel="Serial" title="UDP 遥测镜像转发 (外部 VOFA+ / PlotJuggler)" keyPath="serial.udpForwardEnabled" description="开启后，将收到的 JustFloat 数据帧同步镜像转发至指定 UDP 地址。" modified={settings.serial.udpForwardEnabled !== defaults.serial.udpForwardEnabled || settings.serial.udpForwardPort !== defaults.serial.udpForwardPort} onReset={() => { resetOne('serial.udpForwardEnabled'); resetOne('serial.udpForwardPort') }}>
          <div className="flex items-center gap-2 flex-wrap">
            <label className="inline-flex items-center gap-1.5 cursor-pointer mr-2">
              <input type="checkbox" checked={settings.serial.udpForwardEnabled} onChange={(e) => saveField({ serial: { udpForwardEnabled: e.target.checked } })} className="accent-[#007acc]" />
              <span className="text-[12px]">启用转发</span>
            </label>
            <input value={settings.serial.udpForwardHost} onChange={(e) => saveField({ serial: { udpForwardHost: e.target.value } })} className={`w-32 font-mono py-1 ${SETTINGS_INPUT_CLS}`} placeholder="127.0.0.1" />
            <span className="text-[#777]">:</span>
            <input type="number" min={1024} max={65535} value={settings.serial.udpForwardPort} onChange={(e) => saveField({ serial: { udpForwardPort: Number(e.target.value) } })} className={`w-24 font-mono py-1 ${SETTINGS_INPUT_CLS}`} />
          </div>
        </SettingRow>
      )}

      {/* Toolchains */}
      {section === 'toolchains' && !isSearching && (
        <div className="flex items-center justify-between pb-1">
          <div className="text-[12px] text-[#a0a0aa]">留空表示自动探测；如工具安装在非默认盘符，可手动填入绝对路径覆盖。</div>
          <button
            onClick={async () => {
              setRescanning(true)
              try {
                await onRefreshEnv()
                onNotify('已完成本地工具链与外部 EDA 重新扫描')
              } finally {
                setRescanning(false)
              }
            }}
            className="px-2.5 py-1 rounded bg-[#2a2d34] hover:bg-[#363a44] text-[#9cdcfe] text-[11px] flex items-center gap-1"
          >
            <RefreshCw size={12} className={rescanning ? 'animate-spin' : ''} /> 重新扫描本机
          </button>
        </div>
      )}
      {([
        { key: 'gccPath', title: 'arm-none-eabi-gcc 路径', desc: 'ARM GCC 编译器可执行文件或其 bin 目录。', env: envInfo?.local_stm32?.arm_none_eabi_gcc },
        { key: 'addr2linePath', title: 'arm-none-eabi-addr2line 路径', desc: '用于 HardFault PC/LR 源码行反查。', env: envInfo?.local_stm32?.arm_none_eabi_addr2line },
        { key: 'openocdPath', title: 'OpenOCD 路径', desc: '用于 ST-Link / CMSIS-DAP 烧录与调试。', env: envInfo?.local_stm32?.openocd },
        { key: 'cubeProgrammerPath', title: 'STM32_Programmer_CLI 路径', desc: 'ST 官方 CLI 烧录工具路径。', env: envInfo?.local_stm32?.stm32_programmer_cli },
        { key: 'jlcedaPath', title: '嘉立创 EDA Pro 安装目录', desc: '用于状态检测与快速定位外部 lceda-pro。', env: envInfo?.local_eda?.jlceda_pro },
        { key: 'altiumX2Path', title: 'Altium Designer (X2.exe) 路径', desc: '支持填入安装目录或直接填入 X2.exe 绝对路径。', env: envInfo?.local_eda?.altium_designer },
      ] as const).map((tc) => {
        const curVal = settings.toolchains[tc.key]
        const isMod = curVal !== defaults.toolchains[tc.key]
        if (!showRow('toolchains', `toolchains.${tc.key} ${tc.title} ${tc.desc}`, isMod)) return null
        return (
          <SettingRow key={tc.key} sectionLabel="Toolchains" title={tc.title} keyPath={`toolchains.${tc.key}`} description={tc.desc} modified={isMod} onReset={() => resetOne(`toolchains.${tc.key}`)}>
            <div className="space-y-1">
              <input value={curVal} onChange={(e) => saveField({ toolchains: { [tc.key]: e.target.value } })} placeholder={tc.env?.path ? `已自动检测到：${tc.env.path}` : '留空自动探测，或输入绝对路径'} className={`w-full font-mono text-[11.5px] ${SETTINGS_INPUT_CLS}`} />
              <div className="text-[10.5px] flex items-center gap-1.5">
                {tc.env?.ok ? (
                  <span className="text-emerald-300 flex items-center gap-1"><CheckCircle2 size={11} /> 就绪：{tc.env.path}</span>
                ) : (
                  <span className="text-amber-300">未检测到（不影响内置模拟/仿真模式）</span>
                )}
              </div>
            </div>
          </SettingRow>
        )
      })}
    </>
  )
}
