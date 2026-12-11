"""Download only the AVeriTeC knowledge-store files our samples need.

    backend/.venv/bin/python -m bench.fetch_averitec_store

The official dev knowledge store is one 11.5 GB zip (36.6 GB unpacked) on the
public Hugging Face *model* repo chenxwh/AVeriTeC (linked from fever.ai; no
sign-in needed). We only need the claims in bench/samples/averitec_*_claims.jsonl
(30 claims, about 0.7 GB), so this reads the zip's central directory with HTTP
range requests and fetches just those members, checking each one's CRC-32.

Output: data/averitec/knowledge_store/dev/<claim_id>.json (gitignored), the
layout retrieval/averitec.py reads. Rerunning skips files already complete.
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
import urllib.request
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
URL = "https://huggingface.co/chenxwh/AVeriTeC/resolve/main/data_store/knowledge_store/dev_knowledge_store.zip"
OUT = ROOT / "data" / "averitec" / "knowledge_store" / "dev"
SAMPLES = Path(__file__).resolve().parent / "samples"
CHUNK = 8 * 1024 * 1024


def _get(url: str, start: int | None = None, end: int | None = None, method: str = "GET"):
    headers = {"User-Agent": "rumor-mill-course-project"}
    if start is not None:
        headers["Range"] = f"bytes={start}-{end}"
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers, method=method), timeout=120)


def central_directory(url: str) -> dict[str, dict]:
    size = int(_get(url, method="HEAD").headers["Content-Length"])
    tail = _get(url, max(0, size - 200_000), size - 1).read()
    i = tail.rfind(b"PK\x06\x06")  # ZIP64 end of central directory
    if i >= 0:
        cd_size, cd_off = struct.unpack("<QQ", tail[i + 40:i + 56])
    else:
        i = tail.rfind(b"PK\x05\x06")
        cd_size, cd_off = struct.unpack("<II", tail[i + 12:i + 20])
    cd = _get(url, cd_off, cd_off + cd_size - 1).read()
    entries, p = {}, 0
    while p < len(cd) and cd[p:p + 4] == b"PK\x01\x02":
        method, = struct.unpack("<H", cd[p + 10:p + 12])
        crc, csize, usize = struct.unpack("<III", cd[p + 16:p + 28])
        fl, el, cl = struct.unpack("<HHH", cd[p + 28:p + 34])
        off, = struct.unpack("<I", cd[p + 42:p + 46])
        name = cd[p + 46:p + 46 + fl].decode()
        extra = cd[p + 46 + fl:p + 46 + fl + el]
        q = 0
        while q + 4 <= len(extra):  # ZIP64 extended sizes/offset
            hid, hl = struct.unpack("<HH", extra[q:q + 4])
            if hid == 1:
                r = q + 4
                if usize == 0xFFFFFFFF:
                    usize = struct.unpack("<Q", extra[r:r + 8])[0]; r += 8
                if csize == 0xFFFFFFFF:
                    csize = struct.unpack("<Q", extra[r:r + 8])[0]; r += 8
                if off == 0xFFFFFFFF:
                    off = struct.unpack("<Q", extra[r:r + 8])[0]; r += 8
            q += 4 + hl
        if not name.endswith("/"):
            entries[Path(name).stem] = {"name": name, "method": method, "crc": crc,
                                        "csize": csize, "usize": usize, "offset": off}
        p += 46 + fl + el + cl
    return entries


def fetch_member(url: str, e: dict, dest: Path) -> None:
    lh = _get(url, e["offset"], e["offset"] + 29).read()
    fnl, exl = struct.unpack("<HH", lh[26:30])
    start = e["offset"] + 30 + fnl + exl
    resp = _get(url, start, start + e["csize"] - 1)
    if e["method"] not in (0, 8):
        raise RuntimeError(f"{e['name']}: unsupported compression method {e['method']}")
    dec = zlib.decompressobj(-15) if e["method"] == 8 else None
    crc, n = 0, 0
    tmp = dest.with_suffix(".part")
    with tmp.open("wb") as f:
        while chunk := resp.read(CHUNK):
            out = dec.decompress(chunk) if dec else chunk
            crc = zlib.crc32(out, crc); n += len(out); f.write(out)
        if dec:
            out = dec.flush()
            crc = zlib.crc32(out, crc); n += len(out); f.write(out)
    if n != e["usize"] or (crc & 0xFFFFFFFF) != e["crc"]:
        tmp.unlink()
        raise RuntimeError(f"{e['name']}: size or CRC mismatch")
    tmp.replace(dest)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--claims", nargs="*", type=Path,
                    default=sorted(SAMPLES.glob("averitec_*_claims.jsonl")), help="claims files to cover")
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--dry-run", action="store_true",
                    help="only check that every claim is in the store and report the download size")
    args = ap.parse_args(argv)

    ids = sorted({json.loads(line)["claim_id"] for f in args.claims for line in f.read_text().split("\n") if line.strip()},
                 key=int)
    args.out.mkdir(parents=True, exist_ok=True)
    index = central_directory(URL)
    missing = [i for i in ids if i not in index]
    if missing:
        sys.exit(f"claims not in the knowledge store: {missing}")
    todo = [i for i in ids if not ((args.out / f"{i}.json").exists()
                                   and (args.out / f"{i}.json").stat().st_size == index[i]["usize"])]
    total = sum(index[i]["csize"] for i in todo)
    if args.dry_run:
        print(f"{len(ids)} claims, all in the store; {len(todo)} to download ({total / 1e9:.2f} GB)")
        return
    print(f"{len(ids)} claims needed, {len(ids) - len(todo)} already present; downloading {total / 1e9:.2f} GB", flush=True)
    for k, i in enumerate(todo, 1):
        fetch_member(URL, index[i], args.out / f"{i}.json")
        print(f"  [{k}/{len(todo)}] {i}.json ({index[i]['usize'] / 1e6:.0f} MB) ok", flush=True)
    print(f"done -> {args.out}", flush=True)


if __name__ == "__main__":
    main()
