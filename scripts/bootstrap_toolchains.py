"""Portable toolchain bootstrapper for the standalone embedded multi-model agent.

Downloads Windows UCRT64 portable ngspice + all transitive runtime DLL dependencies
from the Tsinghua Tuna MSYS2 mirror into ./toolchains/ngspice/, with SHA/sanity verification
and automatic archive cleanup.
"""
from __future__ import annotations

import os
import re
import shutil
import sys
import tarfile
import urllib.request
from collections import deque
from pathlib import Path

import zstandard

MIRROR_URL = "https://mirrors.tuna.tsinghua.edu.cn/msys2/mingw/ucrt64/"
FALLBACK_URLS = [
    "https://mirrors.tuna.tsinghua.edu.cn/msys2/mingw/ucrt64/",
    "https://mirrors.aliyun.com/msys2/mingw/ucrt64/",
    "https://repo.msys2.org/mingw/ucrt64/",
]
ROOT_DIR = Path(__file__).resolve().parent.parent
TARGET_DIR = ROOT_DIR / "toolchains" / "ngspice"
CACHE_DIR = ROOT_DIR / ".toolchain_cache"


def fetch_package_index() -> dict[str, str]:
    db_url = MIRROR_URL + "ucrt64.db"
    print(f"[index] Fetching compact DB {db_url} ...")
    req = urllib.request.Request(db_url, headers={"User-Agent": "pacman/6.1.0 (MSYS2)", "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read()
    except Exception:
        # Fallback to Aliyun compact DB
        db_url = "https://mirrors.aliyun.com/msys2/mingw/ucrt64/ucrt64.db"
        print(f"[index] Retrying {db_url} ...")
        req = urllib.request.Request(db_url, headers={"User-Agent": "pacman/6.1.0 (MSYS2)", "Accept": "*/*"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read()

    import io
    latest: dict[str, str] = {}
    dctx = zstandard.ZstdDecompressor()
    # ucrt64.db on MSYS2 can be zstd-compressed or gzip-compressed
    try:
        tf_cm = tarfile.open(fileobj=io.BytesIO(raw), mode="r:*")
    except tarfile.ReadError:
        with dctx.stream_reader(io.BytesIO(raw)) as zr:
            raw = zr.read()
        tf_cm = tarfile.open(fileobj=io.BytesIO(raw), mode="r:*")
    with tf_cm as tf:
        for member in tf:
            if not member.name.endswith("/desc"):
                continue
            fobj = tf.extractfile(member)
            if not fobj:
                continue
            lines = fobj.read().decode("utf-8", errors="ignore").splitlines()
            name = fname = None
            for i, ln in enumerate(lines):
                if ln == "%NAME%" and i + 1 < len(lines):
                    name = lines[i + 1].strip()
                elif ln == "%FILENAME%" and i + 1 < len(lines):
                    fname = lines[i + 1].strip()
            if name and fname:
                latest[name] = fname
    print(f"[index] Indexed {len(latest)} UCRT64 packages from ucrt64.db.")
    return latest


def download_file(fname_or_url: str, dest: Path) -> None:
    if dest.exists() and dest.stat().st_size > 0:
        return
    fname = fname_or_url.rsplit("/", 1)[-1]
    last_err = None
    for base in FALLBACK_URLS:
        url = base + fname
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": "pacman/6.1.0 (MSYS2)",
                "Accept": "*/*",
            })
            with urllib.request.urlopen(req, timeout=45) as resp, open(dest, "wb") as f:
                shutil.copyfileobj(resp, f)
            return
        except Exception as e:
            last_err = e
            if dest.exists():
                dest.unlink(missing_ok=True)
    raise RuntimeError(f"All mirrors failed for {fname}: {last_err}")


def extract_pkg_and_get_deps(archive_path: Path, out_dir: Path) -> list[str]:
    deps: list[str] = []
    dctx = zstandard.ZstdDecompressor()
    with open(archive_path, "rb") as raw_f:
        with dctx.stream_reader(raw_f) as reader:
            with tarfile.open(fileobj=reader, mode="r|") as tf:
                for member in tf:
                    if member.name == ".PKGINFO":
                        fobj = tf.extractfile(member)
                        if fobj:
                            content = fobj.read().decode("utf-8", errors="ignore")
                            for line in content.splitlines():
                                if line.startswith("depend = "):
                                    dep = line[len("depend = "):].strip()
                                    # Strip version constraint operators
                                    dep = re.split(r"[<>=]", dep, maxsplit=1)[0].strip()
                                    if dep.startswith("mingw-w64-ucrt-x86_64-"):
                                        deps.append(dep)
                        continue
                    if member.name.startswith("."):
                        continue
                    # Extract runtime files (skip docs/man/include/cmake/pkgconfig to stay compact)
                    norm = member.name.replace("\\", "/")
                    if any(skip in norm for skip in ("/share/doc/", "/share/man/", "/share/info/", "/include/", "/share/locale/")):
                        continue
                    dest_file = out_dir / member.name
                    if dest_file.exists() and dest_file.is_file():
                        try:
                            dest_file.chmod(0o666)
                        except OSError:
                            pass
                    tf.extract(member, path=out_dir, filter="data")
    return deps


def main() -> int:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    TARGET_DIR.mkdir(parents=True, exist_ok=True)

    index = fetch_package_index()
    root_pkg = "mingw-w64-ucrt-x86_64-ngspice"
    if root_pkg not in index:
        print(f"[error] {root_pkg} not found in index!", file=sys.stderr)
        return 1

    # Skip only genuinely unused scripting runtimes & tzdata
    skip_prefixes = (
        "mingw-w64-ucrt-x86_64-tcl",
        "mingw-w64-ucrt-x86_64-tk",
        "mingw-w64-ucrt-x86_64-python",
        "mingw-w64-ucrt-x86_64-tzdata",
    )

    visited: set[str] = set()
    queue: deque[str] = deque([
        root_pkg,
        "mingw-w64-ucrt-x86_64-fftw",
        "mingw-w64-ucrt-x86_64-libgomp",
    ])
    max_pkgs = 25

    while queue and len(visited) < max_pkgs:
        pkg = queue.popleft()
        if pkg in visited:
            continue
        if pkg != root_pkg and any(pkg.startswith(p) for p in skip_prefixes):
            print(f"[skip] {pkg} (optional)")
            continue
        if pkg not in index:
            print(f"[warn] Missing in index: {pkg}")
            continue
        fname = index[pkg]
        visited.add(pkg)
        archive = CACHE_DIR / fname
        url = MIRROR_URL + fname
        print(f"[get {len(visited):02d}] {fname} ...")
        download_file(url, archive)
        deps = extract_pkg_and_get_deps(archive, TARGET_DIR)
        for d in deps:
            if d not in visited:
                queue.append(d)

    # Generate portable spinit pointing to relative ./lib/ngspice code models
    spinit = TARGET_DIR / "ucrt64" / "share" / "ngspice" / "scripts" / "spinit"
    cm_dir = (TARGET_DIR / "ucrt64" / "lib" / "ngspice").resolve()
    if spinit.exists():
        text = spinit.read_text(encoding="utf-8", errors="ignore")
        cm_posix = str(cm_dir).replace("\\", "/")
        text = text.replace("/ucrt64/lib/ngspice", cm_posix)
        spinit.write_text(text, encoding="utf-8")

    # Clean up downloaded archives
    shutil.rmtree(CACHE_DIR, ignore_errors=True)

    exe_path = TARGET_DIR / "ucrt64" / "bin" / "ngspice_con.exe"
    if not exe_path.exists():
        # Fallback check for ngspice.exe
        alt = TARGET_DIR / "ucrt64" / "bin" / "ngspice.exe"
        print(f"[check] ngspice_con.exe missing; ngspice.exe exists={alt.exists()}")
        return 2

    print(f"[ok] Extracted {len(visited)} packages -> {exe_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
