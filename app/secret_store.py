"""Windows native secret vault (win32cred primary + DPAPI encrypted fallback)."""
from __future__ import annotations

import base64
import json
from typing import Any

from app.paths import CONFIG_DIR

DPAPI_STORE_FILE = CONFIG_DIR / "secrets.dpapi.json"
CRED_TARGET_PREFIX = "BlinkMaster/relay/"
CRED_USER_NAME = "BlinkMaster"


def _target_name(key_id: str) -> str:
    return f"{CRED_TARGET_PREFIX}{key_id}"


def mask_secret(secret: str) -> str:
    if not secret:
        return ""
    if len(secret) >= 4:
        return f"****{secret[-4:]}"
    return "****"


def _load_dpapi_map() -> dict[str, str]:
    if not DPAPI_STORE_FILE.exists():
        return {}
    try:
        data = json.loads(DPAPI_STORE_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_dpapi_map(data: dict[str, str]) -> None:
    DPAPI_STORE_FILE.parent.mkdir(parents=True, exist_ok=True)
    DPAPI_STORE_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _write_wincred(key_id: str, secret: str) -> bool:
    try:
        import win32cred

        cred: dict[str, Any] = {
            "Type": win32cred.CRED_TYPE_GENERIC,
            "TargetName": _target_name(key_id),
            "UserName": CRED_USER_NAME,
            "CredentialBlob": secret.encode("utf-8"),
            "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE,
        }
        win32cred.CredWrite(cred, 0)
        return True
    except Exception:
        return False


def _read_wincred(key_id: str) -> str | None:
    try:
        import win32cred

        cred = win32cred.CredRead(_target_name(key_id), win32cred.CRED_TYPE_GENERIC, 0)
        blob = cred.get("CredentialBlob")
        if blob is None:
            return None
        if isinstance(blob, str):
            return blob
        raw = bytes(blob)
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return raw.decode("utf-16le", errors="ignore").rstrip("\x00")
    except Exception:
        return None


def _delete_wincred(key_id: str) -> None:
    try:
        import win32cred

        win32cred.CredDelete(_target_name(key_id), win32cred.CRED_TYPE_GENERIC, 0)
    except Exception:
        pass


def _write_dpapi(key_id: str, secret: str) -> bool:
    try:
        import win32crypt

        encrypted = win32crypt.CryptProtectData(
            secret.encode("utf-8"),
            "BlinkMaster",
            None,
            None,
            None,
            0,
        )
        store = _load_dpapi_map()
        store[key_id] = base64.b64encode(encrypted).decode("ascii")
        _save_dpapi_map(store)
        return True
    except Exception:
        return False


def _read_dpapi(key_id: str) -> str | None:
    store = _load_dpapi_map()
    encoded = store.get(key_id)
    if not encoded:
        return None
    try:
        import win32crypt

        raw = base64.b64decode(encoded.encode("ascii"))
        _, decrypted = win32crypt.CryptUnprotectData(raw, None, None, None, 0)
        return decrypted.decode("utf-8")
    except Exception:
        return None


def _delete_dpapi(key_id: str) -> None:
    store = _load_dpapi_map()
    if key_id in store:
        store.pop(key_id, None)
        if store:
            _save_dpapi_map(store)
        else:
            DPAPI_STORE_FILE.unlink(missing_ok=True)


def save_secret(key_id: str, secret: str) -> str:
    """Persist secret in Windows Credential Manager (primary) and DPAPI vault (fallback/mirror)."""
    clean = (secret or "").strip()
    if not clean:
        delete_secret(key_id)
        return "none"
    wincred_ok = _write_wincred(key_id, clean)
    dpapi_ok = _write_dpapi(key_id, clean)
    if wincred_ok:
        return "wincred"
    if dpapi_ok:
        return "dpapi"
    raise RuntimeError("无法写入 Windows 凭据管理器或 DPAPI 加密存储")


def load_secret(key_id: str = "default") -> tuple[str, str]:
    """Load secret returning (plaintext_value, backend_name)."""
    val = _read_wincred(key_id)
    if val:
        return val, "wincred"
    val = _read_dpapi(key_id)
    if val:
        return val, "dpapi"
    return "", "none"


def delete_secret(key_id: str = "default") -> None:
    _delete_wincred(key_id)
    _delete_dpapi(key_id)
