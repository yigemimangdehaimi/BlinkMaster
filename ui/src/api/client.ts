/** Typed REST API helpers for BlinkMaster frontend modules. */

export async function apiGet<T = any>(url: string): Promise<T> {
  const resp = await fetch(url)
  return (await resp.json()) as T
}

export async function apiPost<T = any>(url: string, body?: unknown): Promise<T> {
  const resp = await fetch(url, {
    method: 'POST',
    headers: body !== undefined ? { 'Content-Type': 'application/json' } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  return (await resp.json()) as T
}

export const ideApi = {
  getWorkspace: () => apiGet('/api/v1/ide/workspace'),
  listFiles: () => apiGet('/api/v1/ide/files'),
  getFile: (path: string) => apiGet(`/api/v1/ide/file?path=${encodeURIComponent(path)}`),
  saveFile: (path: string, content: string, encoding: string) =>
    apiPost('/api/v1/ide/file', { path, content, encoding }),
  openFolder: (payload: { path?: string; native_dialog?: boolean }) =>
    apiPost('/api/v1/ide/open_folder', payload),
  search: (q: string) => apiGet(`/api/v1/ide/search?q=${encodeURIComponent(q)}`),
  listSnapshots: (relPath: string) =>
    apiGet(`/api/v1/ide/snapshots?rel_path=${encodeURIComponent(relPath)}`),
  restoreSnapshot: (snapshotId: string, relPath: string) =>
    apiPost('/api/v1/ide/snapshots/restore', { snapshot_id: snapshotId, rel_path: relPath }),
  acceptPatch: (patchId: string) => apiPost(`/api/v1/ide/patches/${patchId}/accept`),
  rejectPatch: (patchId: string) => apiPost(`/api/v1/ide/patches/${patchId}/reject`),
  acceptAllPatches: () => apiPost('/api/v1/ide/patches/accept_all'),
  rejectAllPatches: () => apiPost('/api/v1/ide/patches/reject_all'),
}

export const serialApi = {
  getPorts: () => apiGet('/api/v1/serial/ports'),
  send: (cmd: string, source = 'user') => apiPost('/api/v1/serial/send', { cmd, source }),
  estop: () => apiPost('/api/v1/serial/estop'),
  resetEstop: () => apiPost('/api/v1/serial/reset_estop'),
  setGuardrail: (allowed: boolean) => apiPost('/api/v1/serial/guardrail', { auto_experiment_allowed: allowed }),
  capture: (durationMs: number, stimulusCmd: string, preTriggerMs: number) =>
    apiPost('/api/v1/telemetry/capture', { duration_ms: durationMs, stimulus_cmd: stimulusCmd, pre_trigger_ms: preTriggerMs }),
}

export const mcuApi = {
  build: () => apiPost('/api/v1/mcu/build'),
  flash: () => apiPost('/api/v1/mcu/flash'),
  decodeFault: () => apiPost('/api/v1/mcu/decode_fault', {}),
  liveWatch: (payload: Record<string, unknown>) => apiPost('/api/v1/mcu/live_watch', payload),
  inspectSvd: (peripheral: string, register: string, hexValue: string) =>
    apiPost('/api/v1/mcu/svd', { peripheral, register, hex_value: hexValue }),
}

export const simEdaApi = {
  runSpice: (circuit: string, rOhm: number, cUf: number, lUh: number) =>
    apiPost('/api/v1/sim/spice', { circuit, r_ohm: rOhm, c_uf: cUf, l_uh: lUh }),
  runSpiceSweep: (payload: Record<string, unknown>) => apiPost('/api/v1/sim/spice_sweep', payload),
  calcStackup: (stackupId: string, widthMm: number, gapMm: number) =>
    apiPost('/api/v1/sim/stackup', { stackup_id: stackupId, width_mm: widthMm, gap_mm: gapMm }),
  auditEda: () => apiPost('/api/v1/eda/audit'),
  getEdaStatus: () => apiGet('/api/v1/eda/status'),
  callBridge: (payload: Record<string, unknown>) => apiPost('/api/v1/eda/bridge', payload),
}

export const settingsApi = {
  getEnv: (force = false) => apiGet(`/api/v1/env${force ? '?force=true' : ''}`),
  getTools: () => apiGet('/api/v1/ai/tools'),
  getSquadConfig: () => apiGet('/api/v1/squad/config'),
  getSettings: () => apiGet('/api/v1/settings'),
  saveSettings: (payload: Record<string, unknown>) => apiPost('/api/v1/settings', payload),
  testAiConnection: (baseUrl: string, apiKey?: string) =>
    apiPost('/api/v1/settings/ai/test_connection', { base_url: baseUrl, api_key: apiKey || undefined }),
  manageSkill: (payload: Record<string, unknown>) => apiPost('/api/v1/settings/skills', payload),
}
