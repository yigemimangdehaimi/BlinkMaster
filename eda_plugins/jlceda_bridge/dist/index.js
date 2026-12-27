// Compiled runtime entry for EasyEDA Pro (blinkmaster-jlceda-bridge v1.0.0)
(function (global) {
  var WS_ID = 'blinkmaster_eda_ws';
  var DEFAULT_WS_URL = 'ws://127.0.0.1:18666/ws/eda/jlceda';

  function sendJson(obj) {
    try { eda.sys_WebSocket.send(WS_ID, JSON.stringify(obj)); } catch (e) {
      if (eda.sys_ToastMessage) eda.sys_ToastMessage.showMessage('BlinkMaster WS error: ' + e, 2);
    }
  }

  async function handleRpc(req) {
    var id = req && req.id;
    var method = req && req.method;
    var params = (req && req.params) || {};
    try {
      var result = { ok: true };
      if (method === 'ping') {
        result = { ok: true, client: 'jlceda_pro', bridge_version: '1.0.0' };
      } else if (method === 'push_bom' || method === 'place_lcsc_bom') {
        var items = params.bom_items || [];
        var placed = 0;
        for (var i = 0; i < items.length; i++) {
          var item = items[i];
          if (!item || !item.lcsc) continue;
          var hits = await eda.lib_Device.search(item.lcsc);
          if (Array.isArray(hits) && hits.length > 0) {
            await eda.sch_PrimitiveComponent.create(hits[0], 100 + (placed % 5) * 180, 100 + Math.floor(placed / 5) * 140);
            placed += 1;
          }
        }
        result = { ok: true, placed_count: placed, requested_count: items.length };
      } else if (method === 'get_netlist' || method === 'get_live_netlist_bom') {
        result = { ok: true, netlist: (await eda.sch_Netlist.getNetlist()) || '' };
      } else if (method === 'run_drc') {
        result = { ok: true, drc: await eda.pcb_Drc.check(true, false, true) };
      } else if (method === 'search_device') {
        var kw = String(params.keyword || '').trim();
        var limit = Number(params.limit || 20);
        var isLcsc = /^C\d+$/i.test(kw);
        var hits = isLcsc
          ? await eda.lib_Device.searchByProperties({ supplierId: kw.toUpperCase() }, undefined, undefined, undefined, limit, 1)
          : await eda.lib_Device.search(kw, undefined, undefined, undefined, limit, 1);
        var items = Array.isArray(hits)
          ? hits.slice(0, limit).map(function (h) {
              return {
                uuid: (h && h.uuid) || '',
                name: (h && (h.name || h.title)) || kw,
                supplierId: (h && (h.supplierId || h.lcsc)) || '',
                manufacturer: (h && (h.manufacturer || h.brand)) || '',
                footprint: (h && (h.footprintName || (h.footprint && h.footprint.name))) || '',
                classification: (h && h.classification) || '',
              };
            })
          : [];
        result = { ok: true, count: items.length, items: items };
      } else {
        throw new Error('Unsupported RPC method: ' + method);
      }
      sendJson({ jsonrpc: '2.0', id: id, result: result });
    } catch (err) {
      sendJson({ jsonrpc: '2.0', id: id, error: { code: -32000, message: String((err && err.message) || err) } });
    }
  }

  function connectBridge(wsUrl) {
    eda.sys_WebSocket.register(
      WS_ID,
      wsUrl || DEFAULT_WS_URL,
      function (msg) {
        try {
          var parsed = JSON.parse(String((msg && msg.data) || msg));
          if (parsed && parsed.method) handleRpc(parsed);
        } catch (e) {}
      },
      function () {
        sendJson({ type: 'hello', client: 'jlceda_pro', version: '1.0.0' });
        if (eda.sys_ToastMessage) eda.sys_ToastMessage.showMessage('已连接点灯大师 AI 战队桥');
      }
    );
  }

  async function pushNetlistAndBom() {
    sendJson({ type: 'netlist_push', netlist: (await eda.sch_Netlist.getNetlist()) || '' });
  }

  async function runDrcToAi() {
    sendJson({ type: 'drc_push', drc: await eda.pcb_Drc.check(true, false, true) });
  }

  global.connectBridge = connectBridge;
  global.pushNetlistAndBom = pushNetlistAndBom;
  global.runDrcToAi = runDrcToAi;
  global.activate = function () { connectBridge(DEFAULT_WS_URL); };
})(typeof globalThis !== 'undefined' ? globalThis : this);
