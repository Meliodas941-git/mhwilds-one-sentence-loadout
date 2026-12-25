#!/usr/bin/env python3
"""Fetch the mhdatalab Wilds database snapshots (Brotli) into data/raw.

The set-builder at https://mhdatalab.com/wilds/set-builder is a Vite/React SPA.
Its real JSON lives under https://mhdatalab.com/db/wilds/<dir>/<file>.json and is
served with ``Content-Encoding: br``. curl --compressed transparently decodes
Brotli when we explicitly send ``Accept-Encoding: br``.

This script saves the *decompressed* response body byte-for-byte under
``data/raw/mhdatalab/`` (original server JSON structure, no renaming/reshaping).
The normalized tables are produced separately by build_mhdatalab_tables.py.

Usage:
  python scripts/fetch_mhdatalab_data.py                 # refresh all
  python scripts/fetch_mhdatalab_data.py --only decorations,weapon
  python scripts/fetch_mhdatalab_data.py --discover       # try to refresh version hashes from the SPA bundle
  python scripts/fetch_mhdatalab_data.py --build          # fetch then rebuild derived tables

Notes:
  - Requires the system ``curl`` (used for reliable Brotli decoding).
  - Version hashes below were captured 2026-12-24. If the site rotates them,
    either pass --discover or update VERSION_HASH. A stale hash usually returns
    the SPA HTML shell (1.1KB) instead of JSON; the script detects that and
    refuses to overwrite a valid snapshot.
  - This only downloads public read-only JSON. Respect mhdatalab's terms and
    rate limits; do not hammer the server.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "mhdatalab"
MANIFEST = RAW / "fetch_manifest.json"

SITE = "https://mhdatalab.com"
SET_BUILDER = "https://mhdatalab.com/wilds/set-builder"
BASE = f"{SITE}/db/wilds"

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
HEADERS = [
    "-H", f"User-Agent: {UA}",
    "-H", "Accept: application/json,*/*",
    "-H", "Accept-Encoding: br",
    "-H", "Accept-Language: zh-CN,zh;q=0.9",
]

# Directory version hashes captured from the SPA's fetchJson directory map.
VERSION_HASH = {
    "decorations": "48c1af2b",
    "skill": "4ded1f13",
    "equipment": "968bef1e",
    "weapon": "bde5b159",
    "item": "494f02ae",
}

WEAPON_TYPES = [
    "gs", "ls", "db", "sns", "hammer", "hh", "lance", "gl",
    "sa", "cb", "ig", "bow", "lbg", "hbg",
]

# Relative paths under data/raw/mhdatalab.
ENDPOINTS = [
    "decorations/decorations.json",
    "skill/skills.json",
    "skill/skills_detail.json",
    "skill/meal_skills.json",
    "equipment/armor.json",
    "equipment/armor_upgrade.json",
    "equipment/amulets.json",
    "equipment/random_amulet_rules.json",
    "equipment/charms.json",
    "equipment/specialized_tools.json",
    "item/items.json",
] + [f"weapon/{t}.json" for t in WEAPON_TYPES]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def curl_fetch(url: str, dest: Path) -> dict:
    """Download url to dest via curl; return parsed response metadata."""
    with tempfile.NamedTemporaryFile(delete=False) as hf:
        header_path = Path(hf.name)
    try:
        cmd = [
            "curl", "-sSL", "--compressed", "--max-time", "120",
            "-D", str(header_path), "-o", str(dest),
            *HEADERS, url,
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            raise RuntimeError(f"curl failed for {url}: {proc.stderr.strip()}")
        headers = parse_headers(header_path.read_text(encoding="utf-8", errors="replace"))
        return headers
    finally:
        header_path.unlink(missing_ok=True)


def parse_headers(text: str) -> dict:
    out: dict[str, str] = {}
    for line in text.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            out[k.strip().lower()] = v.strip()
    return out


def looks_like_spa_shell(data: bytes) -> bool:
    """A stale hash returns the Vite index.html shell, not JSON."""
    head = data.lstrip()[:200]
    return head.startswith(b"<!doctype html") or head.startswith(b"<html")


def discover_hashes() -> dict[str, str]:
    """Best-effort: read the SPA HTML, find the JS bundle, extract dir hashes."""
    try:
        with tempfile.TemporaryDirectory() as td:
            html_path = Path(td) / "index.html"
            curl_fetch(SET_BUILDER, html_path)
            html = html_path.read_text(encoding="utf-8", errors="replace")
            js_refs = re.findall(r'src="([^"]+\.js)"', html)
            found: dict[str, str] = {}
            for ref in js_refs:
                js_url = ref if ref.startswith("http") else SITE + ref
                js_path = Path(td) / "bundle.js"
                try:
                    curl_fetch(js_url, js_path)
                except RuntimeError:
                    continue
                text = js_path.read_text(encoding="utf-8", errors="replace")
                for m in re.finditer(
                    r'"(decorations|skill|equipment|weapon|item|additional-data)"\s*:\s*"([0-9a-f]{6,12})"',
                    text,
                ):
                    found[m.group(1)] = m.group(2)
            return found
    except Exception as exc:  # discovery is optional
        print(f"[warn] hash discovery failed: {exc}", file=sys.stderr)
        return {}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", default="",
                    help="comma-separated dirs/files to refresh, e.g. decorations,weapon/gs")
    ap.add_argument("--discover", action="store_true",
                    help="try to refresh version hashes from the live SPA bundle")
    ap.add_argument("--build", action="store_true",
                    help="run build_mhdatalab_tables.py after fetching")
    ap.add_argument("--force", action="store_true",
                    help="rewrite files even when content is unchanged")
    args = ap.parse_args()

    if shutil.which("curl") is None:
        print("error: curl is required for Brotli decoding. Install curl or use a "
              "browser/HTTP client that sends Accept-Encoding: br and decompresses it.",
              file=sys.stderr)
        return 2

    hashes = dict(VERSION_HASH)
    if args.discover:
        discovered = discover_hashes()
        if discovered:
            print(f"[info] discovered hashes: {discovered}")
            hashes.update(discovered)
        else:
            print("[warn] no hashes discovered; using built-in manifest")

    only = {x.strip() for x in args.only.split(",") if x.strip()}
    RAW.mkdir(parents=True, exist_ok=True)
    manifest = {
        "source": "mhdatalab",
        "setBuilder": SET_BUILDER,
        "baseUrl": BASE,
        "fetchedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "requestHeaders": {
            "User-Agent": UA,
            "Accept": "application/json,*/*",
            "Accept-Encoding": "br",
            "Accept-Language": "zh-CN,zh;q=0.9",
        },
        "files": {},
    }

    for rel in ENDPOINTS:
        if only and not any(rel == o or rel.startswith(o + "/") or rel.startswith(o) for o in only):
            continue
        dir_key = rel.split("/", 1)[0]
        v = hashes.get(dir_key)
        url = f"{BASE}/{rel}" + (f"?v={v}" if v else "")
        dest = RAW / rel
        dest.parent.mkdir(parents=True, exist_ok=True)

        with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as tmp:
            tmp_name = Path(tmp.name)
        try:
            headers = curl_fetch(url, tmp_name)
            data = tmp_name.read_bytes()
        finally:
            tmp_name.unlink(missing_ok=True)

        if looks_like_spa_shell(data):
            print(f"[skip] {rel}: got SPA HTML shell (stale hash?) — not overwriting")
            manifest["files"][rel] = {"status": "spa_shell_rejected", "url": url}
            continue

        digest = sha256_bytes(data)
        existing = dest.read_bytes() if dest.exists() else None
        changed = existing != data
        if changed or args.force or not dest.exists():
            dest.write_bytes(data)
            action = "updated" if changed else "written"
        else:
            action = "unchanged"

        manifest["files"][rel] = {
            "status": action,
            "url": url,
            "versionHash": v,
            "contentEncoding": headers.get("content-encoding", "identity"),
            "etag": headers.get("etag"),
            "lastModified": headers.get("last-modified"),
            "decompressedBytes": len(data),
            "sha256": digest,
        }
        print(f"[{action}] {rel} {len(data)}B {headers.get('content-encoding','identity')}")

    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"manifest -> {MANIFEST}")

    if args.build:
        print("[info] rebuilding normalized tables ...")
        rc = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_mhdatalab_tables.py")])
        return rc.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
