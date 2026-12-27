"""Conversational multi-turn spec refiner (rules + live LCSC search + optional LLM relay)."""
from __future__ import annotations

import copy
import json
import re
from typing import Any

import httpx

from app.arch.lcsc_catalog import PART_BY_LCSC
from app.arch.lcsc_live_client import search_lcsc_live
from app.arch.pinmux_planner import plan_conflict_free_pinmux

_MCU_KEYWORDS: list[tuple[tuple[str, ...], str, str]] = [
    (("h743", "h7", "高性能", "480mhz"), "C117347", "切换至 STM32H743VIT6 (480MHz M7, 2MB Flash)"),
    (("f407", "f4"), "C15739", "切换至 STM32F407VET6 (168MHz M4, 512KB Flash, LQFP-100)"),
    (("g473",), "C529361", "切换至 STM32G473RCT6 (170MHz M4, 3x FDCAN, LQFP-64)"),
    (("g431", "g4"), "C529355", "切换至 STM32G431CBT6 (170MHz M4 + CORDIC/FMAC)"),
    (("g070", "g0"), "C529336", "切换至 STM32G070CBT6 (64MHz M0+ 低成本主控)"),
    (("f103rc", "rct6"), "C8324", "切换至 STM32F103RCT6 (72MHz M3, 256KB Flash)"),
    (("f103", "c8t6", "极致降本", "便宜主控"), "C8734", "切换至 STM32F103C8T6 (经典高性价比主控)"),
    (("esp32", "wifi", "蓝牙", "无线"), "C2913202", "切换至 ESP32-S3-WROOM-1-N16R8 (Wi-Fi/BLE 模组)"),
]
_LCSC_CODE_RE = re.compile(r"\b(C\d{3,9})\b", re.IGNORECASE)
_LIVE_ADD_RE = re.compile(r"(?:增加|添加|加入|加一颗|加一片|加一个|搜一下|搜索)\s*([A-Za-z0-9_\-\.+/]{3,28})")
_LIVE_SWAP_RE = re.compile(r"(?:换成|替换为|改为|主控换|升级为)\s*([A-Za-z0-9_\-\.+/]{3,28})")


def _ensure_slot(
    slots: list[dict[str, Any]],
    slot_id: str,
    role: str,
    designator: str,
    qty: int,
    lcsc: str,
    alt_lcscs: list[str],
    reason: str,
    extra_part: dict[str, Any] | None = None,
) -> bool:
    if any(s.get("slot_id") == slot_id or s.get("selected_lcsc") == lcsc for s in slots):
        return False
    cands = [copy.deepcopy(extra_part)] if extra_part else []
    for c in [lcsc, *alt_lcscs]:
        if c in PART_BY_LCSC and not any(x.get("lcsc") == c for x in cands):
            cands.append(copy.deepcopy(PART_BY_LCSC[c]))
    slots.append({
        "slot_id": slot_id,
        "role": role,
        "designator": designator,
        "qty": qty,
        "selected_lcsc": lcsc,
        "reason": reason,
        "candidates": cands,
    })
    return True


def _apply_deterministic_rules(spec: dict[str, Any], instruction: str) -> list[str]:
    low = (instruction or "").strip().lower()
    slots: list[dict[str, Any]] = spec.setdefault("bom_slots", [])
    ifaces = list(spec.get("interfaces") or [])
    feats = list(spec.get("features") or [])
    actions: list[str] = []
    pinmux_dirty = False

    for kws, lcsc, msg in _MCU_KEYWORDS:
        if any(k in low for k in kws):
            mcu_slot = next((s for s in slots if s.get("slot_id") == "mcu"), None)
            if mcu_slot and lcsc in PART_BY_LCSC:
                mcu_slot["selected_lcsc"] = lcsc
                if not any(c.get("lcsc") == lcsc for c in mcu_slot.get("candidates", [])):
                    mcu_slot.setdefault("candidates", []).insert(0, copy.deepcopy(PART_BY_LCSC[lcsc]))
                actions.append(msg)
                break

    if any(k in low for k in ("基础库", "降本", "省换料", "basic")):
        switched = 0
        for s in slots:
            cur = PART_BY_LCSC.get(s.get("selected_lcsc", ""))
            if cur and not cur["basic_lib"]:
                alt = next((c for c in s.get("candidates", []) if c.get("basic_lib")), None)
                if alt:
                    s["selected_lcsc"] = alt["lcsc"]
                    switched += 1
        if switched or "换" not in low:
            actions.append(f"已优化 {switched} 项器件为嘉立创基础库（免 ¥20/种换料费）")

    if any(k in low for k in ("w25q", "flash", "存储", "字库", "ota")):
        if _ensure_slot(slots, "spi_flash", "SPI NOR Flash (16MB)", "U10", 1, "C97521", [], "用于 OTA 升级缓存、参数日志或中文字库"):
            actions.append("新增 W25Q128JVSIQ (C97521) 16MB SPI Flash")
        if "SPI" not in ifaces:
            ifaces.append("SPI")
            pinmux_dirty = True
        if "SPI_FLASH" not in feats:
            feats.append("SPI_FLASH")
            pinmux_dirty = True

    if any(k in low for k in ("eeprom", "at24", "掉电保存", "校准参数")):
        if _ensure_slot(slots, "eeprom", "I2C EEPROM (2Kbit)", "U11", 1, "C6482", [], "基础库掉电参数存储（PID/偏移量校准）"):
            actions.append("新增 AT24C02C-SSHM-T (C6482, 基础库) EEPROM")
        if "I2C" not in ifaces:
            ifaces.append("I2C")
            pinmux_dirty = True

    if any(k in low for k in ("光耦", "隔离", "el357")):
        if _ensure_slot(slots, "optocoupler", "工业输入隔离光耦", "U12-U15", 4, "C32571", [], "EL357N 3750Vrms 隔离保护，基础库零换料费"):
            actions.append("新增 4x EL357N(B)(TA)-G (C32571, 基础库) 光耦隔离")
        if "ISOLATION" not in feats:
            feats.append("ISOLATION")
            pinmux_dirty = True

    if any(k in low for k in ("tvs", "防反", "浪涌", "smbj", "ss34", "保护")):
        added_any = False
        if _ensure_slot(slots, "tvs_vin", "电源 TVS 浪涌抑制", "D2", 1, "C88321", [], "SMBJ24CA 600W 双向 TVS 保护，基础库"):
            added_any = True
        if _ensure_slot(slots, "ss34_vin", "防反接/续流肖特基", "D3", 1, "C8678", [], "SS34 40V/3A 肖特基二极管，基础库"):
            added_any = True
        if added_any:
            actions.append("新增 SMBJ24CA (C88321) 浪涌 TVS 与 SS34 (C8678) 防反接二极管（均为基础库）")

    if any(k in low for k in ("ina226", "功耗", "功率计", "电量")):
        if _ensure_slot(slots, "ina226", "I2C 数字功率监控", "U16", 1, "C47839", ["C7950"], "16-bit I2C 电压/电流/功率高精度监控"):
            actions.append("新增 INA226AIDGSR (C47839) 功率监控芯片")
        if "I2C" not in ifaces:
            ifaces.append("I2C")
            pinmux_dirty = True

    if any(k in low for k in ("tmc2209", "步进", "静音驱动")):
        if _ensure_slot(slots, "stepper_drv", "静音步进驱动器", "U17", 1, "C465772", ["C50506"], "TMC2209 UART 配置 StealthChop2 静音驱动"):
            actions.append("新增 TMC2209-LA-T (C465772) 静音步进驱动")

    if any(k in low for k in ("加can", "增加can", "新增can", "带can", "fdcan")) and "CAN" not in ifaces:
        ifaces.append("CAN")
        _ensure_slot(slots, "can_phy", "CAN 总线收发器", "U6", 1, "C12084", ["C38642"], "3.3V 直连 FDCAN/bxCAN 收发器")
        _ensure_slot(slots, "res_120", "总线端接电阻 120Ω", "R7-R8", 2, "C22787", [], "CAN/RS485 总线端接匹配（基础库）")
        actions.append("新增 CAN 总线收发器 SN65HVD230DR (C12084) 及 120Ω 端接电阻")
        pinmux_dirty = True

    if any(k in low for k in ("485", "modbus")) and "RS485" not in ifaces:
        ifaces.append("RS485")
        _ensure_slot(slots, "rs485_phy", "RS-485 总线收发器", "U7", 1, "C8963", [], "3.3V 半双工 RS-485 Modbus 收发器")
        _ensure_slot(slots, "res_120", "总线端接电阻 120Ω", "R7-R8", 2, "C22787", [], "CAN/RS485 总线端接匹配（基础库）")
        actions.append("新增 RS-485 收发器 SP3485EN (C8963) 并自动分配无冲突引脚")
        pinmux_dirty = True

    if any(k in low for k in ("晶振", "hse", "8mhz")):
        if _ensure_slot(slots, "xtal_8m", "外部 HSE 8MHz 晶振", "Y1", 1, "C9002", [], "STM32 外部高精度时钟源（基础库）"):
            actions.append("新增 X32258MSB4SI (C9002, 基础库) 8MHz 晶振")

    vm = re.search(r"\b(5|12|24|36)\s*v\b", low)
    if vm:
        new_v = f"{vm.group(1)}V"
        if new_v != spec.get("voltage"):
            spec["voltage"] = new_v
            actions.append(f"输入供电电压调整为 {new_v}")

    if "2层" in low or "双层" in low:
        spec["layers"] = 2
        spec["stackup_id"] = "JLC0216-1.6mm"
        actions.append("PCB 叠层切换为 2层 JLC0216-1.6mm")
    elif "4层" in low or "四层" in low:
        spec["layers"] = 4
        spec["stackup_id"] = "JLC04161H-7628"
        actions.append("PCB 叠层切换为 4层 JLC04161H-7628")

    if "oled" in low and "OLED" not in feats:
        feats.append("OLED")
        if "I2C" not in ifaces:
            ifaces.append("I2C")
        actions.append("预留 I2C OLED 显示接口与上拉引脚")
        pinmux_dirty = True

    spec["interfaces"] = ifaces
    spec["features"] = feats
    if pinmux_dirty:
        spec["peripheral_budget"] = plan_conflict_free_pinmux(spec.get("domain", "general_mcu"), ifaces, feats)
    return actions


def _apply_live_lcsc_resolution(spec: dict[str, Any], instruction: str, lib_pref: str) -> list[str]:
    """Resolve explicit Cxxxxx codes or model names via live LCSC / JLCPCB search API."""
    slots: list[dict[str, Any]] = spec.setdefault("bom_slots", [])
    actions: list[str] = []

    for code in _LCSC_CODE_RE.findall(instruction or ""):
        c = code.upper()
        if any(s.get("selected_lcsc") == c for s in slots):
            continue
        res = search_lcsc_live(query=c, in_stock_only=False, page_size=5)
        hit = next((x for x in (res.get("items") or []) if x.get("lcsc") == c), None)
        if hit and _ensure_slot(slots, f"live_{c.lower()}", hit.get("category") or "立创实时器件", f"U{len(slots)+1}", 1, c, [], hit.get("summary") or "立创商城实时检索加入", extra_part=hit):
            actions.append(f"立创实时命中并加入 {hit['mpn']} ({c}, ¥{hit.get('price_cny', 0)}, 库存 {hit.get('stock', 0)})")

    if actions:
        return actions

    m_swap = _LIVE_SWAP_RE.search(instruction or "")
    if m_swap:
        kw = m_swap.group(1).strip()
        if kw.upper() not in ("F103", "F407", "G431", "G473", "G070", "H743", "ESP32"):
            res = search_lcsc_live(query=kw, library_type=lib_pref, in_stock_only=True, page_size=5)
            hit = (res.get("items") or [None])[0]
            if hit:
                target = next((s for s in slots if s.get("slot_id") == "mcu"), slots[0] if slots else None)
                if target:
                    target["selected_lcsc"] = hit["lcsc"]
                    cands = target.setdefault("candidates", [])
                    if not any(x.get("lcsc") == hit["lcsc"] for x in cands):
                        cands.insert(0, hit)
                    actions.append(f"立创实时检索并将 {target.get('designator')} 替换为 {hit['mpn']} ({hit['lcsc']}, ¥{hit.get('price_cny', 0)}, 库存 {hit.get('stock', 0)})")
                    return actions

    m_add = _LIVE_ADD_RE.search(instruction or "")
    if m_add:
        kw = m_add.group(1).strip()
        res = search_lcsc_live(query=kw, library_type=lib_pref, in_stock_only=True, page_size=5)
        hit = (res.get("items") or [None])[0]
        if hit and _ensure_slot(slots, f"live_{hit['lcsc'].lower()}", hit.get("category") or kw, f"U{len(slots)+1}", 1, hit["lcsc"], [], hit.get("summary") or f"立创实时检索：{kw}", extra_part=hit):
            actions.append(f"立创实时检索并加入 {hit['mpn']} ({hit['lcsc']}, ¥{hit.get('price_cny', 0)}, 库存 {hit.get('stock', 0)})")
    return actions


def _try_llm_enrichment(spec: dict[str, Any], instruction: str, squad: Any) -> list[str]:
    if squad is None:
        return []
    try:
        role = squad._get_role("hardware")
        base_url, api_key = squad._resolve_endpoint_and_key(role)
        if not base_url or not api_key:
            return []
        sys_prompt = (
            "你是资深嵌入式硬件架构师。请根据用户指令只返回严格 JSON："
            '{"search_and_add":[{"role":"角色","designator":"U_EXT","keyword":"立创真实型号或中文参数","basic_only":false}],'
            '"replace_slots":[{"slot_id":"mcu","keyword":"替代型号关键词"}],'
            '"notes":["简短中文工程建议"]}。'
            "注意：不要编造 C 编号，只需给出真实型号或参数关键词，系统会实时调用立创商城 API 核验库存与价格。"
        )
        is_loopback = ("127.0.0.1" in base_url) or ("localhost" in base_url)
        with httpx.Client(timeout=18.0, trust_env=not is_loopback) as cli:
            r = cli.post(
                f"{base_url.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": role.get("model", "gpt-4o-mini"),
                    "temperature": 0.2,
                    "max_tokens": 500,
                    "messages": [
                        {"role": "system", "content": sys_prompt},
                        {"role": "user", "content": f"当前项目: {spec.get('project_title')}\n现有槽位: {[s.get('slot_id') for s in spec.get('bom_slots', [])]}\n指令: {instruction}"},
                    ],
                },
            )
            if r.status_code != 200:
                return []
            txt = r.json()["choices"][0]["message"]["content"]
            m = re.search(r"\{[\s\S]*\}", txt)
            if not m:
                return []
            data = json.loads(m.group(0))
            added: list[str] = []
            slots = spec.setdefault("bom_slots", [])
            for req_add in (data.get("search_and_add") or [])[:4]:
                kw = str(req_add.get("keyword") or "").strip()
                if not kw:
                    continue
                lr = search_lcsc_live(query=kw, library_type="basic" if req_add.get("basic_only") else "all", in_stock_only=True, page_size=3)
                hit = (lr.get("items") or [None])[0]
                if hit and _ensure_slot(slots, f"llm_{hit['lcsc'].lower()}", str(req_add.get("role") or hit.get("category") or kw), str(req_add.get("designator") or f"U{len(slots)+1}"), 1, hit["lcsc"], [], hit.get("summary") or kw, extra_part=hit):
                    added.append(f"AI+立创实时新增 {hit['mpn']} ({hit['lcsc']}, 库存 {hit.get('stock', 0)})")
            for rep in (data.get("replace_slots") or [])[:3]:
                sid = str(rep.get("slot_id") or "")
                kw = str(rep.get("keyword") or "").strip()
                slot = next((s for s in slots if s.get("slot_id") == sid), None)
                if not slot or not kw:
                    continue
                lr = search_lcsc_live(query=kw, in_stock_only=True, page_size=3)
                hit = (lr.get("items") or [None])[0]
                if hit:
                    slot["selected_lcsc"] = hit["lcsc"]
                    cands = slot.setdefault("candidates", [])
                    if not any(x.get("lcsc") == hit["lcsc"] for x in cands):
                        cands.insert(0, hit)
                    added.append(f"AI+立创实时替换 {sid} → {hit['mpn']} ({hit['lcsc']})")
            for note in (data.get("notes") or [])[:3]:
                s = str(note).strip()
                if s:
                    spec.setdefault("architecture_notes", []).append(f"[AI] {s}")
            return added
    except Exception:
        return []


def refine_spec(
    advisor: Any,
    spec: dict[str, Any],
    instruction: str,
    squad: Any = None,
    use_llm: bool = True,
) -> dict[str, Any]:
    updated = copy.deepcopy(spec)
    low = (instruction or "").lower()
    lib_pref = "basic" if ("基础库" in low or "basic" in low) else "all"
    actions = _apply_deterministic_rules(updated, instruction)
    if not actions:
        actions.extend(_apply_live_lcsc_resolution(updated, instruction, lib_pref))
    llm_used = False
    if use_llm and squad is not None:
        llm_actions = _try_llm_enrichment(updated, instruction, squad)
        if llm_actions:
            llm_used = True
            actions.extend(llm_actions)
    if not actions:
        actions.append(f"已记录需求说明「{instruction.strip()[:40]}」，可在「立创商城实时搜料」页签中检索并一键入表")
        updated.setdefault("architecture_notes", []).append(f"迭代备注: {instruction.strip()[:120]}")

    updated = advisor.recalculate_spec(updated)
    return {
        "ok": True,
        "instruction": instruction,
        "actions": actions,
        "llm_used": llm_used,
        "summary_text": "；".join(actions),
        "spec": updated,
    }
