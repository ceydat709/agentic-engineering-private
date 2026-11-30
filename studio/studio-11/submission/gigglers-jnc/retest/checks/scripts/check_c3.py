"""c3 check: does the AVeriTeC adapter read the real knowledge store completely?

Usage: python check_c3.py <backend dir> <store dir>
"""
import asyncio, glob, json, os, re, sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
STORE = Path(sys.argv[2])
from rumor_mill.retrieval.averitec import AveritecRetrieval  # noqa: E402

ODD = "  \x85\x0b\x0c\x1c\x1d\x1e"


def target(path):
    """The first page whose JSON line holds a character splitlines() breaks on."""
    for line in path.read_text(encoding="utf-8", errors="ignore").split("\n"):
        if line.strip() and any(c in line for c in ODD):
            page = json.loads(line)
            text = " ".join(page.get("url2text") or []) if isinstance(page.get("url2text"), list) else str(page.get("url2text"))
            words = sorted({w for w in re.findall(r"[A-Za-z]{6,}", text)}, key=lambda w: (-len(w), w))[:12]
            return page.get("url"), " ".join(words)
    return None, None


async def main():
    files = sorted(STORE.glob("*.json"))
    errors, found, tried = 0, 0, 0
    for p in files:
        cid = p.stem
        url, query = target(p)
        try:
            ad = AveritecRetrieval(cid, STORE)
            res = await ad.search(query or "the government said", claim_id=cid)
        except Exception as e:
            errors += 1
            print(f"{cid}: raised {type(e).__name__}: {str(e)[:160]}")
            continue
        if url:
            tried += 1
            hit = any(r.url == url for r in res)
            found += hit
            if not hit:
                print(f"{cid}: target page not in top {len(res)}: {url[:90]}")
    print(f"files={len(files)} errors={errors} odd-line pages found={found}/{tried}")
    ok = errors == 0 and tried > 0 and found >= tried - 2
    print("RESULT", "pass" if ok else "fail")


asyncio.run(main())
