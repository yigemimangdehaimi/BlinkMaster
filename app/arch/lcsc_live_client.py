"""Live LCSC (szlcsc.com / pro.lceda.cn) & JLCPCB SMT component search & BOM sync (M5.8)."""
from __future__ import annotations

import copy
import json
import re
import threading
import time
from typing import Any

import httpx

from app.arch.lcsc_catalog import PART_BY_LCSC, register_parts_into_catalog, search_lcsc_catalog
from app.paths import USER_DATA_DIR

LCEDA_SEARCH_URL = "https://pro.lceda.cn/api/eda/product/search"
JLCPCB_SMT_URL = "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList/v2"
USD_TO_CNY = 7.25
CACHE_TTL_SEC = 300.0
CACHE_FILE = USER_DATA_DIR / "lcsc_live_cache.json"

_BASE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "application/json",
}
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_HAS_CJK_RE = re.compile(r"[\u4e00-\u9fff]")

_lock = threading.Lock()
_query_cache: dict[str, tuple[float, dict[str, Any]]] = {}
_part_cache: dict[str, dict[str, Any]] = {}


def _load_disk_cache() -> None:
    try:
        if CACHE_FILE.exists():
            data = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                parts = list(data.values())
                _part_cache.update({str(k).upper(): v for k, v in data.items() if isinstance(v, dict)})
                register_parts_into_catalog(parts)
    except Exception:
        pass


def _save_disk_cache() -> None:
    try:
        CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        with _lock:
            items = list(_part_cache.items())[-600:]
        CACHE_FILE.write_text(json.dumps(dict(items), ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


_load_disk_cache()


def _strip_html(val: Any) -> str:
    return _HTML_TAG_RE.sub("", str(val or "")).strip()


def _parse_int(val: Any, default: int = 0) -> int:
    try:
        return int(float(str(val).replace(",", "").strip()))
    except Exception:
        return default


def _parse_float(val: Any, default: float = 0.0) -> float:
    try:
        return float(str(val).strip())
    except Exception:
        return default


def _extract_attrs(raw_attrs: Any) -> list[dict[str, str]]:
    skip = {"Supplier", "Add into BOM", "Convert to PCB", "Symbol", "Footprint", "3D Model", "3D Model Title", "3D Model Transform", "Name", "Designator", "Datasheet", "LCSC Part Name", "Manufacturer", "Manufacturer Part", "Supplier Part", "Supplier Footprint", "JLCPCB Part Class"}
    out: list[dict[str, str]] = []
    if isinstance(raw_attrs, dict):
        for k, v in raw_attrs.items():
            if k in skip or not v or str(v).strip() in ("-", "null"):
                continue
            out.append({"name": str(k), "value": str(v)[:40]})
            if len(out) >= 8:
                break
    elif isinstance(raw_attrs, list):
        for item in raw_attrs:
            if not isinstance(item, dict):
                continue
            k = item.get("attribute_name_en") or item.get("name") or ""
            v = item.get("attribute_value_name") or item.get("value") or ""
            if not k or not v or str(v).strip() == "-":
                continue
            out.append({"name": str(k), "value": str(v)[:40]})
            if len(out) >= 8:
                break
    return out


def _normalize_lceda_item(item: dict[str, Any]) -> dict[str, Any]:
    code = str(item.get("code") or "").strip().upper()
    item_id = item.get("id")
    jlc_cls = str(item.get("JLCPCB Part Class") or "").lower()
    basic_lib = "basic" in jlc_cls
    preferred_lib = "preferred" in jlc_cls
    tiers: list[dict[str, Any]] = []
    for t in (item.get("priceList") or []):
        if isinstance(t, dict) and t.get("price") is not None:
            tiers.append({"min_qty": _parse_int(t.get("startNumber"), 1), "price_cny": round(_parse_float(t.get("price")), 4)})
    tiers.sort(key=lambda x: x["min_qty"])
    price_cny = tiers[0]["price_cny"] if tiers else 0.0
    img_raw = str(item.get("image") or "")
    image_url = img_raw.split("<$>")[0].strip() if img_raw else ""
    dev_info = item.get("device_info") or {}
    return {
        "lcsc": code,
        "mpn": _strip_html(item.get("model") or item.get("highlightModel") or code),
        "brand": _strip_html(item.get("brandName") or ""),
        "category": _strip_html(item.get("catalogName") or "other"),
        "package": _strip_html(item.get("standard") or "SMD"),
        "basic_lib": basic_lib,
        "preferred_lib": preferred_lib,
        "smt_available": bool(item.get("canPaster", True)),
        "price_cny": round(price_cny, 4),
        "tier_prices": tiers[:5],
        "stock": _parse_int(item.get("stockNumber"), 0),
        "summary": _strip_html(item.get("name") or item.get("highlightDesc") or item.get("desc") or "")[:120],
        "lcsc_url": f"https://item.szlcsc.com/{item_id}.html" if item_id else f"https://so.szlcsc.com/global.html?k={code}",
        "datasheet_url": str(item.get("pdfFileUrl") or (dev_info.get("attributes") or {}).get("Datasheet") or ""),
        "image_url": image_url,
        "eda_device_uuid": str(item.get("hasDevice") or dev_info.get("uuid") or ""),
        "attributes": _extract_attrs(dev_info.get("attributes")),
        "source": "lceda_cn",
    }


def _normalize_jlcpcb_item(item: dict[str, Any]) -> dict[str, Any]:
    code = str(item.get("componentCode") or "").strip().upper()
    lib_type = str(item.get("componentLibraryType") or "").lower()
    basic_lib = lib_type == "base"
    preferred_lib = bool(item.get("preferredComponentFlag"))
    tiers: list[dict[str, Any]] = []
    for t in (item.get("componentPrices") or []):
        if isinstance(t, dict) and t.get("productPrice") is not None:
            tiers.append({"min_qty": _parse_int(t.get("startNumber"), 1), "price_cny": round(_parse_float(t.get("productPrice")) * USD_TO_CNY, 4)})
    tiers.sort(key=lambda x: x["min_qty"])
    price_cny = tiers[0]["price_cny"] if tiers else round(_parse_float(item.get("initialPrice")) * USD_TO_CNY, 4)
    return {
        "lcsc": code,
        "mpn": str(item.get("componentModelEn") or code).strip(),
        "brand": str(item.get("componentBrandEn") or "").strip(),
        "category": str(item.get("firstSortName") or item.get("componentTypeEn") or "other").strip(),
        "package": str(item.get("componentSpecificationEn") or "SMD").strip(),
        "basic_lib": basic_lib,
        "preferred_lib": preferred_lib,
        "smt_available": True,
        "price_cny": round(price_cny, 4),
        "tier_prices": tiers[:5],
        "stock": _parse_int(item.get("stockCount"), 0),
        "summary": str(item.get("erpComponentName") or item.get("describe") or "")[:120],
        "lcsc_url": str(item.get("lcscGoodsUrl") or f"https://so.szlcsc.com/global.html?k={code}"),
        "datasheet_url": str(item.get("dataManualUrl") or item.get("dataManualOfficialLink") or ""),
        "image_url": str(item.get("minImageAccessIdUrl") or item.get("componentImageUrl") or ""),
        "eda_device_uuid": "",
        "attributes": _extract_attrs(item.get("attributes")),
        "source": "jlcpcb_smt",
    }


def _collect_facets(items: list[dict[str, Any]], param_list: list[dict[str, Any]] | None = None) -> dict[str, list[str]]:
    pkgs: list[str] = []
    brands: list[str] = []
    cats: list[str] = []
    for p in (param_list or []):
        pcode = p.get("parameterCode")
        vals = [str(v).split("$")[0].strip() for v in (p.get("parameterValueList") or []) if str(v).strip() not in ("", "-")]
        if pcode == "queryProductStandard":
            pkgs.extend(vals)
        elif pcode == "queryProductGradePlateId":
            brands.extend(vals)
        elif pcode == "queryProductTypeCode":
            cats.extend(vals)
    for it in items:
        if it.get("package") and it["package"] not in pkgs:
            pkgs.append(it["package"])
        if it.get("brand") and it["brand"] not in brands:
            brands.append(it["brand"])
        if it.get("category") and it["category"] not in cats:
            cats.append(it["category"])
    return {
        "packages": list(dict.fromkeys(pkgs))[:24],
        "brands": list(dict.fromkeys(brands))[:24],
        "categories": list(dict.fromkeys(cats))[:20],
    }


def _search_lceda_cn(keyword: str, page: int, page_size: int) -> tuple[list[dict[str, Any]], int, list[dict[str, Any]]]:
    payload = {"keyword": keyword, "currPage": max(1, page), "pageSize": min(60, max(10, page_size)), "needAggs": True}
    with httpx.Client(timeout=8.0, follow_redirects=True) as cli:
        r = cli.post(LCEDA_SEARCH_URL, json=payload, headers=_BASE_HEADERS)
        r.raise_for_status()
        res = (r.json() or {}).get("result") or {}
    raw_list = res.get("productList") or []
    items = [_normalize_lceda_item(x) for x in raw_list if isinstance(x, dict) and str(x.get("code") or "").startswith("C")]
    return items, _parse_int(res.get("total"), len(items)), (res.get("paramList") or [])


def _search_jlcpcb_smt(
    keyword: str, library_type: str, in_stock_only: bool, min_stock: int, sort_by: str, page: int, page_size: int
) -> tuple[list[dict[str, Any]], int]:
    body: dict[str, Any] = {
        "currentPage": max(1, page),
        "pageSize": min(60, max(10, page_size)),
        "keyword": keyword,
        "searchType": 2,
        "stockFlag": bool(in_stock_only),
    }
    if library_type == "basic":
        body["componentLibraryType"] = "base"
    elif library_type == "extended":
        body["componentLibraryType"] = "expand"
    elif library_type == "preferred":
        body["preferredComponentFlag"] = True
    if min_stock > 0:
        body["startStockNumber"] = int(min_stock)
    if sort_by == "stock_desc":
        body["stockSort"] = 2
    headers = {**_BASE_HEADERS, "Origin": "https://jlcpcb.com", "Referer": "https://jlcpcb.com/parts"}
    with httpx.Client(timeout=8.0, follow_redirects=True) as cli:
        r = cli.post(JLCPCB_SMT_URL, json=body, headers=headers)
        r.raise_for_status()
        pg = ((r.json() or {}).get("data") or {}).get("componentPageInfo") or {}
    raw_list = pg.get("list") or []
    items = [_normalize_jlcpcb_item(x) for x in raw_list if isinstance(x, dict) and str(x.get("componentCode") or "").startswith("C")]
    return items, _parse_int(pg.get("total"), len(items))


def _apply_filters_and_sort(
    items: list[dict[str, Any]],
    library_type: str,
    package: str,
    brand: str,
    category: str,
    in_stock_only: bool,
    min_stock: int,
    smt_only: bool,
    sort_by: str,
) -> list[dict[str, Any]]:
    pkg_q = package.strip().lower()
    brd_q = brand.strip().lower()
    cat_q = category.strip().lower()
    out: list[dict[str, Any]] = []
    for it in items:
        if library_type == "basic" and not it.get("basic_lib"):
            continue
        if library_type == "extended" and it.get("basic_lib"):
            continue
        if library_type == "preferred" and not (it.get("preferred_lib") or it.get("basic_lib")):
            continue
        if pkg_q and pkg_q not in str(it.get("package") or "").lower():
            continue
        if brd_q and brd_q not in str(it.get("brand") or "").lower():
            continue
        if cat_q and cat_q not in str(it.get("category") or "").lower():
            continue
        if in_stock_only and "stock" in it and _parse_int(it.get("stock")) <= 0:
            continue
        if min_stock > 0 and _parse_int(it.get("stock")) < min_stock:
            continue
        if smt_only and not it.get("smt_available", True):
            continue
        out.append(it)
    if sort_by == "stock_desc":
        out.sort(key=lambda x: _parse_int(x.get("stock")), reverse=True)
    elif sort_by == "price_asc":
        out.sort(key=lambda x: (_parse_float(x.get("price_cny")) <= 0, _parse_float(x.get("price_cny"))))
    elif sort_by == "price_desc":
        out.sort(key=lambda x: _parse_float(x.get("price_cny")), reverse=True)
    return out


def _offline_fallback(query: str, library_type: str, package: str, brand: str, category: str, in_stock_only: bool, min_stock: int, smt_only: bool, sort_by: str, page_size: int) -> dict[str, Any]:
    pool: dict[str, dict[str, Any]] = {}
    for p in search_lcsc_catalog(query=query, category=None, basic_only=False):
        item = copy.deepcopy(p)
        item.setdefault("stock", 0)
        item.setdefault("tier_prices", [{"min_qty": 1, "price_cny": p.get("price_cny", 0)}] if p.get("price_cny") else [])
        item.setdefault("lcsc_url", f"https://so.szlcsc.com/global.html?k={p['lcsc']}")
        item.setdefault("datasheet_url", "")
        item.setdefault("source", "offline_cache")
        pool[item["lcsc"]] = item
    q_low = query.strip().lower()
    with _lock:
        cached = list(_part_cache.values())
    for c in cached:
        blob = f"{c.get('lcsc')} {c.get('mpn')} {c.get('brand')} {c.get('category')} {c.get('package')} {c.get('summary')}".lower()
        if not q_low or all(tok in blob for tok in q_low.split()):
            pool[c["lcsc"]] = copy.deepcopy(c)
    filtered = _apply_filters_and_sort(list(pool.values()), library_type, package, brand, category, False if not cached else in_stock_only, min_stock, smt_only, sort_by)
    return {
        "ok": True,
        "online": False,
        "source_used": "offline_cache",
        "total": len(filtered),
        "count": min(len(filtered), page_size),
        "facets": _collect_facets(filtered),
        "items": filtered[:page_size],
    }


def search_lcsc_live(
    query: str = "",
    library_type: str = "all",
    package: str = "",
    brand: str = "",
    category: str = "",
    in_stock_only: bool = True,
    min_stock: int = 0,
    smt_only: bool = False,
    sort_by: str = "relevance",
    page: int = 1,
    page_size: int = 24,
    source: str = "auto",
    eda_bridge: Any = None,
    offline_only: bool = False,
) -> dict[str, Any]:
    kw = (query or "").strip()
    lib = (library_type or "all").strip().lower()
    src = (source or "auto").strip().lower()
    ps = max(1, min(60, int(page_size or 24)))
    if offline_only or (not kw and src not in ("jlcpcb_smt",)):
        return _offline_fallback(kw, lib, package, brand, category, in_stock_only, min_stock, smt_only, sort_by, ps)

    cache_key = json.dumps([kw, lib, package, brand, category, in_stock_only, min_stock, smt_only, sort_by, page, ps, src], ensure_ascii=False)
    now = time.time()
    with _lock:
        hit = _query_cache.get(cache_key)
        if hit and (now - hit[0]) < CACHE_TTL_SEC:
            return copy.deepcopy(hit[1])

    # Option 1: Connected JLCEDA Pro desktop bridge
    if src == "jlceda_bridge" and eda_bridge is not None:
        br = eda_bridge.call_jlceda("search_device", {"keyword": kw, "limit": ps})
        if br.get("ok") and br.get("live_connected"):
            raw_hits = (br.get("result") or {}).get("items") or []
            norm = []
            for h in raw_hits:
                code = str(h.get("supplierId") or h.get("lcsc") or "").upper()
                if not code:
                    continue
                norm.append({
                    "lcsc": code, "mpn": str(h.get("name") or code), "brand": str(h.get("manufacturer") or ""),
                    "category": str(h.get("classification") or "EDA库"), "package": str(h.get("footprint") or "SMD"),
                    "basic_lib": False, "preferred_lib": False, "smt_available": True, "price_cny": 0.0,
                    "tier_prices": [], "stock": 0, "summary": "来自已连接的嘉立创 EDA Pro 桌面系统库",
                    "lcsc_url": f"https://so.szlcsc.com/global.html?k={code}", "datasheet_url": "",
                    "eda_device_uuid": str(h.get("uuid") or ""), "attributes": [], "source": "jlceda_bridge",
                })
            res = {"ok": True, "online": True, "source_used": "jlceda_bridge", "total": len(norm), "count": len(norm), "facets": _collect_facets(norm), "items": norm[:ps]}
            register_parts_into_catalog(norm)
            return res

    eff_kw = " ".join(x for x in (kw, package.strip(), brand.strip()) if x).strip()
    items: list[dict[str, Any]] = []
    param_list: list[dict[str, Any]] = []
    total = 0
    used_src = ""
    err_msg = ""

    try:
        prefer_jlc = src == "jlcpcb_smt" or (src == "auto" and lib in ("basic", "preferred") and not _HAS_CJK_RE.search(kw))
        if prefer_jlc:
            items, total = _search_jlcpcb_smt(eff_kw, lib, in_stock_only, min_stock, sort_by, page, max(ps, 30))
            used_src = "jlcpcb_smt"
            if src == "auto" and items:
                try:
                    cn_items, _, cn_params = _search_lceda_cn(eff_kw, 1, 25)
                    param_list = cn_params
                    cn_map = {x["lcsc"]: x for x in cn_items}
                    for it in items:
                        m = cn_map.get(it["lcsc"])
                        if m:
                            if m.get("price_cny", 0) > 0:
                                it["price_cny"] = m["price_cny"]
                                it["tier_prices"] = m["tier_prices"]
                            it["lcsc_url"] = m["lcsc_url"]
                            if m.get("brand"):
                                it["brand"] = m["brand"]
                            it["eda_device_uuid"] = m.get("eda_device_uuid", "")
                    used_src = "lceda_cn+jlcpcb_smt"
                except Exception:
                    pass
        else:
            items, total, param_list = _search_lceda_cn(eff_kw, page, max(ps, 40))
            used_src = "lceda_cn"
    except Exception as exc:
        err_msg = str(exc)
        try:
            if used_src == "lceda_cn" or not prefer_jlc:
                items, total = _search_jlcpcb_smt(eff_kw, lib, in_stock_only, min_stock, sort_by, page, max(ps, 30))
                used_src = "jlcpcb_smt"
            else:
                items, total, param_list = _search_lceda_cn(eff_kw, page, max(ps, 40))
                used_src = "lceda_cn"
        except Exception as exc2:
            fb = _offline_fallback(kw, lib, package, brand, category, in_stock_only, min_stock, smt_only, sort_by, ps)
            fb["error_detail"] = f"{err_msg}; {exc2}"[:200]
            return fb

    filtered = _apply_filters_and_sort(items, lib, package, brand, category, in_stock_only, min_stock, smt_only, sort_by)
    if items:
        with _lock:
            for it in items:
                _part_cache[it["lcsc"]] = it
        register_parts_into_catalog(items)
        _save_disk_cache()

    res = {
        "ok": True,
        "online": True,
        "source_used": used_src,
        "total": max(total, len(filtered)) if filtered else 0,
        "count": len(filtered[:ps]),
        "facets": _collect_facets(items, param_list),
        "items": filtered[:ps],
    }
    with _lock:
        _query_cache[cache_key] = (now, copy.deepcopy(res))
    return res


def refresh_bom_live(slots: list[dict[str, Any]], offline_only: bool = False) -> dict[str, Any]:
    """Refresh live stock, RMB tier pricing, datasheet & LCSC URLs for every selected BOM slot."""
    updated_slots = copy.deepcopy(slots or [])
    unique_codes = list(dict.fromkeys(str(s.get("selected_lcsc") or "").strip().upper() for s in updated_slots if s.get("selected_lcsc")))
    fetched: dict[str, dict[str, Any]] = {}
    any_online = False

    for code in unique_codes[:35]:
        res = search_lcsc_live(query=code, in_stock_only=False, page_size=5, offline_only=offline_only)
        if res.get("online"):
            any_online = True
        exact = next((x for x in (res.get("items") or []) if x.get("lcsc") == code), None)
        if exact:
            fetched[code] = exact

    stock_alerts: list[dict[str, Any]] = []
    for s in updated_slots:
        code = str(s.get("selected_lcsc") or "").strip().upper()
        info = fetched.get(code)
        qty = max(1, _parse_int(s.get("qty"), 1))
        if not info:
            continue
        cands = s.setdefault("candidates", [])
        idx = next((i for i, c in enumerate(cands) if str(c.get("lcsc") or "").upper() == code), -1)
        if idx >= 0:
            cands[idx] = {**cands[idx], **info}
        else:
            cands.insert(0, info)
        stock = _parse_int(info.get("stock"), 0)
        if any_online and stock < max(10, qty * 5):
            stock_alerts.append({
                "slot_id": s.get("slot_id"),
                "designator": s.get("designator"),
                "lcsc": code,
                "mpn": info.get("mpn"),
                "stock": stock,
                "qty": qty,
                "message": f"{s.get('designator')} {info.get('mpn')} ({code}) 实时库存仅 {stock}，建议切换替代料",
            })

    return {
        "ok": True,
        "online": any_online,
        "refreshed_count": len(fetched),
        "total_unique": len(unique_codes),
        "stock_alerts": stock_alerts,
        "bom_slots": updated_slots,
    }
