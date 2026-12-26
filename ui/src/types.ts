export interface TreeNode {
  name: string
  path: string
  type: 'dir' | 'file'
  ext?: string
  exists?: boolean
  children?: TreeNode[]
}

export interface SymbolItem {
  name: string
  kind: 'function' | 'isr' | 'struct' | 'macro'
  line: number
}

export interface OpenTab {
  path: string
  name: string
  encoding: string
  language: string
  content: string
  dirty: boolean
  symbols: SymbolItem[]
}

export interface StagedPatch {
  patch_id: string
  rel_path: string
  title: string
  summary: string
  encoding: string
  original_content: string
  proposed_content: string
  unified_diff: string
  status: 'pending' | 'accepted' | 'rejected'
}

export interface SerialSample {
  ts: number
  ch: number[]
}

export interface SerialLog {
  ts: number
  level: string
  text: string
  port: string
}

export interface CaptureResult {
  ok: boolean
  capture_id?: string
  samples?: number
  duration_ms?: number
  effective_fs_hz?: number
  csv_url?: string
  plot_url?: string
  channel_stats?: Record<string, any>
  step_response?: {
    target_final?: number
    measured_steady?: number
    overshoot_pct?: number
    rise_time_ms?: number | null
    settling_time_2pct_ms?: number
    steady_state_error?: number
  }
  fft?: {
    channel?: string
    dominant_freq_hz?: number
    snr_db?: number
    top_harmonics?: { freq_hz: number; amplitude: number }[]
  }
}

export interface WorkspaceData {
  root: string
  name: string
  mcu_name: string
  target_name: string
  keil_source: string
  physical_tree: TreeNode[]
  keil_tree: TreeNode[]
  patches: StagedPatch[]
  diagnostics: any[]
  hardfault_marker?: { file: string; line: number; message: string } | null
}

export interface SquadRole {
  id: string
  name: string
  model: string
  color: string
  specialty?: string
  preferred_tools?: string[]
  base_url?: string
  has_custom_key?: boolean
  custom_key_backend?: string
}

export interface ToolTraceCard {
  call_id?: string
  tool: string
  summary: string
  ok?: boolean
  duration_ms?: number
  status?: 'running' | 'done' | 'error'
  args?: Record<string, any>
  round?: number
}

export interface BlackboardState {
  ok: boolean
  ide: Record<string, any>
  serial: Record<string, any>
  last_capture: Record<string, any> | null
  last_sim_result: Record<string, any> | null
  last_eda_audit: Record<string, any> | null
  recent_tool_calls: {
    ts: number
    source: string
    tool: string
    ok: boolean
    duration_ms: number
    summary: string
  }[]
  role_notes: {
    ts: number
    role_id: string
    role_name: string
    mode: string
    summary: string
  }[]
}

export interface SnapshotItem {
  snapshot_id: string
  file_name: string
  size: number
  created_ms: number
}
