/**
 * 点灯大师 (BlinkMaster) — 嘉立创 EDA 专业版 (EasyEDA Pro) 实时 WebSocket 桥接扩展
 * 官方 API 类型参考: @jlceda/pro-api-types (easyeda/easyeda-api-sdk)
 * 前提条件: 在「高级 -> 扩展管理器」中导入 .eext 并勾选「允许外部交互」。
 */

declare const eda: any;

const WS_ID = 'blinkmaster_eda_ws';
const DEFAULT_WS_URL = 'ws://127.0.0.1:18666/ws/eda/jlceda';

function sendJson(obj: Record<string, any>): void {
  try {
    eda.sys_WebSocket.send(WS_ID, JSON.stringify(obj));
  } catch (err) {
    eda.sys_ToastMessage.showMessage(`BlinkMaster WS 发送失败: ${err}`, 2);
  }
}

async function handleRpc(req: any): Promise<void> {
  const { id, method, params } = req || {};
  try {
    let result: any = { ok: true };
    if (method === 'ping') {
      result = { ok: true, client: 'jlceda_pro', bridge_version: '1.0.0' };
    } else if (method === 'push_bom' || method === 'place_lcsc_bom') {
      const items: any[] = params?.bom_items || [];
      let placed = 0;
      let col = 0;
      for (const item of items) {
        if (!item?.lcsc) continue;
        const hits = await eda.lib_Device.search(item.lcsc);
        if (Array.isArray(hits) && hits.length > 0) {
          const x = 100 + (col % 5) * 180;
          const y = 100 + Math.floor(col / 5) * 140;
          await eda.sch_PrimitiveComponent.create(hits[0], x, y);
          placed += 1;
          col += 1;
        }
      }
      result = { ok: true, placed_count: placed, requested_count: items.length };
      eda.sys_ToastMessage.showMessage(`点灯大师已自动摆入 ${placed} 颗立创器件`);
    } else if (method === 'place_net_labels') {
      const labels: any[] = params?.labels || [];
      let created = 0;
      for (const lb of labels) {
        if (Array.isArray(lb.line) && lb.net) {
          await eda.sch_PrimitiveWire.create(lb.line, lb.net);
          created += 1;
        }
      }
      result = { ok: true, created_count: created };
    } else if (method === 'get_netlist' || method === 'get_live_netlist_bom') {
      const netlist = await eda.sch_Netlist.getNetlist();
      result = { ok: true, netlist: netlist || '' };
    } else if (method === 'run_drc') {
      const report = await eda.pcb_Drc.check(true, false, true);
      result = { ok: true, drc: report };
    } else if (method === 'search_device') {
      const kw = String(params?.keyword || '').trim();
      const limit = Number(params?.limit || 20);
      const isLcsc = /^C\d+$/i.test(kw);
      const hits = isLcsc
        ? await eda.lib_Device.searchByProperties({ supplierId: kw.toUpperCase() }, undefined, undefined, undefined, limit, 1)
        : await eda.lib_Device.search(kw, undefined, undefined, undefined, limit, 1);
      const items = Array.isArray(hits)
        ? hits.slice(0, limit).map((h: any) => ({
            uuid: h?.uuid || '',
            name: h?.name || h?.title || kw,
            supplierId: h?.supplierId || h?.lcsc || '',
            manufacturer: h?.manufacturer || h?.brand || '',
            footprint: h?.footprintName || h?.footprint?.name || '',
            classification: h?.classification || '',
          }))
        : [];
      result = { ok: true, count: items.length, items };
    } else {
      throw new Error(`Unsupported BlinkMaster RPC method: ${method}`);
    }
    sendJson({ jsonrpc: '2.0', id, result });
  } catch (err: any) {
    sendJson({ jsonrpc: '2.0', id, error: { code: -32000, message: String(err?.message || err) } });
  }
}

export function connectBridge(wsUrl: string = DEFAULT_WS_URL): void {
  eda.sys_WebSocket.register(
    WS_ID,
    wsUrl,
    (msg: MessageEvent) => {
      try {
        const parsed = JSON.parse(String(msg?.data || msg));
        if (parsed?.method) {
          void handleRpc(parsed);
        }
      } catch {}
    },
    () => {
      sendJson({ type: 'hello', client: 'jlceda_pro', version: '1.0.0' });
      eda.sys_ToastMessage.showMessage('已连接点灯大师 AI 战队桥 (BlinkMaster)');
    }
  );
}

export async function pushNetlistAndBom(): Promise<void> {
  const netlist = await eda.sch_Netlist.getNetlist();
  sendJson({ type: 'netlist_push', netlist: netlist || '' });
  eda.sys_ToastMessage.showMessage('已将当前原理图网表推送给点灯大师 AI');
}

export async function runDrcToAi(): Promise<void> {
  const report = await eda.pcb_Drc.check(true, false, true);
  sendJson({ type: 'drc_push', drc: report });
  eda.sys_ToastMessage.showMessage('已将 DRC 检查报告推送给点灯大师 AI');
}

export function activate(): void {
  connectBridge();
}
