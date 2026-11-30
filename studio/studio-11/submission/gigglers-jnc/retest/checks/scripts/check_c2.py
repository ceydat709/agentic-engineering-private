"""c2 check: can the web adapter open a real Wikipedia page?

Usage: python check_c2.py <backend dir>
"""
import asyncio, sys

sys.path.insert(0, sys.argv[1])
from rumor_mill.retrieval.base import SearchResult  # noqa: E402
from rumor_mill.retrieval.web import WebRetrieval  # noqa: E402

URL = "https://en.wikipedia.org/wiki/Great_Wall_of_China"


async def main():
    ad = WebRetrieval(api_key="unused")
    try:
        doc = await ad.open(SearchResult(result_id="r1", title="Great Wall of China", url=URL))
    except Exception as e:
        print(f"open raised {type(e).__name__}: {str(e)[:300]}")
        doc = None
    if doc is None:
        print("open returned no document")
        ok = False
    else:
        print(f"title={doc.title!r} chars={len(doc.text)} has 'Great Wall'={'Great Wall' in doc.text}")
        ok = len(doc.text) > 2000 and "Great Wall" in doc.text
    print("RESULT", "pass" if ok else "fail")


asyncio.run(main())
