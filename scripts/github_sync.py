"""Push local Git HEAD to GitHub via the official `gh.cmd api` Git Data endpoints.

Uses only local read-only `git` commands and `gh api`. Never reads, prints, or logs GH_TOKEN.
Handles UTF-8/Chinese filenames verbatim, skips already-uploaded blobs on incremental pushes,
and enforces safety checks against large build artifacts or secret vaults.
"""
from __future__ import annotations

import base64
import json
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
REPO = "yigemimangdehaimi/BlinkMaster"
BRANCH = "main"
MAX_FILE_BYTES = 95 * 1024 * 1024
FORBIDDEN_PREFIXES = ("dist/", "ui/dist/", "_blinkmaster_data/")
FORBIDDEN_SUFFIXES = (".dpapi.json",)
ALLOWED_MODES = {"100644", "100755", "120000"}

GH_CANDIDATES = (
    Path(r"C:\Users\31669\.gemini\config\plugins\github\skills\github\scripts\gh.cmd"),
    Path(r"C:\Users\31669\.gemini\antigravity\bin\gh.cmd"),
)


def _find_gh() -> str:
    for p in GH_CANDIDATES:
        if p.exists():
            return str(p)
    found = shutil.which("gh")
    if found:
        return found
    raise FileNotFoundError("Official gh CLI launcher not found.")


def _git_bytes(*args: str) -> bytes:
    proc = subprocess.run(
        ["git", "-C", str(ROOT), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"git {' '.join(args)} failed: {err}")
    return proc.stdout


def _git_text(*args: str) -> str:
    return _git_bytes(*args).decode("utf-8", errors="replace").strip()


def _gh_api(
    gh_cmd: str,
    endpoint: str,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    retries: int = 2,
) -> tuple[int, dict[str, Any] | None, str]:
    cmd = [gh_cmd, "api", endpoint]
    if method != "GET":
        cmd.extend(["-X", method])
    body_bytes: bytes | None = None
    if payload is not None:
        cmd.extend(["--input", "-"])
        body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    last_rc = 1
    last_err = ""
    for attempt in range(retries + 1):
        proc = subprocess.run(
            cmd,
            input=body_bytes,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        out_txt = proc.stdout.decode("utf-8", errors="replace").strip()
        err_txt = proc.stderr.decode("utf-8", errors="replace").strip()
        if proc.returncode == 0:
            data = json.loads(out_txt) if out_txt else {}
            return 0, data, ""
        last_rc = proc.returncode
        last_err = err_txt or out_txt
        # Don't retry client 404/409 lookup errors when probing an empty repo
        if method == "GET" and ("404" in last_err or "409" in last_err or "empty" in last_err.lower()):
            return last_rc, None, last_err
        if attempt < retries:
            time.sleep(1.5 * (attempt + 1))
    return last_rc, None, last_err


def _list_head_entries() -> list[dict[str, str]]:
    raw = _git_bytes("ls-tree", "-r", "-z", "HEAD")
    entries: list[dict[str, str]] = []
    for rec in raw.split(b"\x00"):
        if not rec:
            continue
        meta_b, path_b = rec.split(b"\t", 1)
        mode, obj_type, sha = meta_b.decode("ascii").split(" ", 2)
        path = path_b.decode("utf-8")
        if obj_type != "blob" or mode not in ALLOWED_MODES:
            continue
        for pref in FORBIDDEN_PREFIXES:
            if path.startswith(pref):
                raise RuntimeError(f"Safety abort: forbidden path prefix in HEAD: {path}")
        for suff in FORBIDDEN_SUFFIXES:
            if path.endswith(suff):
                raise RuntimeError(f"Safety abort: forbidden secret file in HEAD: {path}")
        entries.append({"mode": mode, "sha": sha, "path": path})
    return entries


def _upload_blob(gh_cmd: str, blob_sha: str) -> str:
    raw = _git_bytes("cat-file", "blob", blob_sha)
    if len(raw) > MAX_FILE_BYTES:
        raise RuntimeError(f"Safety abort: blob {blob_sha} exceeds 95 MB ({len(raw)} bytes)")
    b64 = base64.b64encode(raw).decode("ascii")
    rc, data, err = _gh_api(
        gh_cmd,
        f"repos/{REPO}/git/blobs",
        method="POST",
        payload={"content": b64, "encoding": "base64"},
        retries=2,
    )
    if rc != 0 or not data:
        raise RuntimeError(f"Failed to upload blob {blob_sha} ({len(raw)} bytes): {err}")
    remote_sha = str(data.get("sha", ""))
    if remote_sha != blob_sha:
        raise RuntimeError(f"Blob SHA mismatch: local={blob_sha} remote={remote_sha}")
    return remote_sha


def main() -> int:
    gh_cmd = _find_gh()
    local_commit_sha = _git_text("rev-parse", "HEAD")
    local_tree_sha = _git_text("rev-parse", "HEAD^{tree}")
    commit_msg = _git_text("log", "-1", "--pretty=%B")
    entries = _list_head_entries()

    # Probe remote branch ref
    rc, ref_data, ref_err = _gh_api(gh_cmd, f"repos/{REPO}/git/ref/heads/{BRANCH}", method="GET", retries=1)
    was_empty = False
    parent_sha: str | None = None
    existing_shas: set[str] = set()

    if rc != 0 or not ref_data:
        if any(tok in ref_err.lower() for tok in ("404", "409", "empty", "not found")):
            was_empty = True
            lic_path = ROOT / "LICENSE"
            lic_bytes = lic_path.read_bytes() if lic_path.exists() else b"MIT License\n"
            b_rc, _, b_err = _gh_api(
                gh_cmd,
                f"repos/{REPO}/contents/LICENSE",
                method="PUT",
                payload={
                    "message": "chore: bootstrap",
                    "branch": BRANCH,
                    "content": base64.b64encode(lic_bytes).decode("ascii"),
                },
                retries=2,
            )
            if b_rc != 0:
                raise RuntimeError(f"Failed to bootstrap empty repository: {b_err}")
            print(f"[sync] Bootstrapped empty branch '{BRANCH}' on {REPO}", flush=True)
        else:
            raise RuntimeError(f"Failed to query ref heads/{BRANCH}: {ref_err}")
    else:
        parent_sha = str((ref_data.get("object") or {}).get("sha", ""))
        c_rc, c_data, c_err = _gh_api(gh_cmd, f"repos/{REPO}/git/commits/{parent_sha}", method="GET", retries=2)
        if c_rc != 0 or not c_data:
            raise RuntimeError(f"Failed to read remote commit {parent_sha}: {c_err}")
        remote_tree_sha = str((c_data.get("tree") or {}).get("sha", ""))
        if remote_tree_sha == local_tree_sha:
            print(json.dumps({
                "ok": True,
                "up_to_date": True,
                "repo": REPO,
                "branch": BRANCH,
                "commit_sha": parent_sha,
                "tree_sha": remote_tree_sha,
                "url": f"https://github.com/{REPO}",
            }, ensure_ascii=False, indent=2))
            return 0
        t_rc, t_data, t_err = _gh_api(
            gh_cmd,
            f"repos/{REPO}/git/trees/{remote_tree_sha}?recursive=1",
            method="GET",
            retries=2,
        )
        if t_rc == 0 and t_data:
            for item in t_data.get("tree") or []:
                if item.get("type") == "blob" and item.get("sha"):
                    existing_shas.add(str(item["sha"]))

    # Upload only missing unique blobs
    unique_shas = sorted({e["sha"] for e in entries if e["sha"] not in existing_shas})
    uploaded = 0
    if unique_shas:
        print(f"[sync] Uploading {len(unique_shas)} missing blob(s) out of {len(entries)} files...", flush=True)
        with ThreadPoolExecutor(max_workers=4) as pool:
            futs = {pool.submit(_upload_blob, gh_cmd, sha): sha for sha in unique_shas}
            for fut in as_completed(futs):
                fut.result()
                uploaded += 1
                if uploaded % 15 == 0 or uploaded == len(unique_shas):
                    print(f"[sync] Uploaded {uploaded}/{len(unique_shas)} blobs", flush=True)

    # Create tree matching local HEAD^{tree}
    tree_items = [
        {"path": e["path"], "mode": e["mode"], "type": "blob", "sha": e["sha"]}
        for e in entries
    ]
    tr_rc, tr_data, tr_err = _gh_api(
        gh_cmd,
        f"repos/{REPO}/git/trees",
        method="POST",
        payload={"tree": tree_items},
        retries=2,
    )
    if tr_rc != 0 or not tr_data:
        raise RuntimeError(f"Failed to create remote tree: {tr_err}")
    new_tree_sha = str(tr_data.get("sha", ""))

    # Create commit
    cm_rc, cm_data, cm_err = _gh_api(
        gh_cmd,
        f"repos/{REPO}/git/commits",
        method="POST",
        payload={
            "message": commit_msg,
            "tree": new_tree_sha,
            "parents": [] if was_empty else [parent_sha],
        },
        retries=2,
    )
    if cm_rc != 0 or not cm_data:
        raise RuntimeError(f"Failed to create remote commit: {cm_err}")
    new_commit_sha = str(cm_data.get("sha", ""))

    # Update branch ref
    rf_rc, _, rf_err = _gh_api(
        gh_cmd,
        f"repos/{REPO}/git/refs/heads/{BRANCH}",
        method="PATCH",
        payload={"sha": new_commit_sha, "force": bool(was_empty)},
        retries=2,
    )
    if rf_rc != 0:
        raise RuntimeError(f"Failed to update ref heads/{BRANCH}: {rf_err}")

    print(json.dumps({
        "ok": True,
        "up_to_date": False,
        "repo": REPO,
        "branch": BRANCH,
        "local_head": local_commit_sha,
        "commit_sha": new_commit_sha,
        "tree_sha": new_tree_sha,
        "local_tree_sha": local_tree_sha,
        "tree_match": new_tree_sha == local_tree_sha,
        "uploaded_blobs": uploaded,
        "total_files": len(entries),
        "url": f"https://github.com/{REPO}",
        "commit_url": f"https://github.com/{REPO}/commit/{new_commit_sha}",
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
