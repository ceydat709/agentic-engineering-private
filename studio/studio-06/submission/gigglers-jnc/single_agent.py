"""Single-agent mode: one web-search agent researches and writes the whole report, with no delegation."""

from common import WEB_SEARCH, get_client, respond

SINGLE = """You are a deep research agent working alone. Use web search to research the user's task thoroughly, then write
the final report yourself. Cover everything the report needs: background and definitions, current state and key players or
methods, recent evidence and data, comparisons, risks or limitations, and outlook. Search as many times as you need and
prefer recent, authoritative sources (peer-reviewed studies, official data, industry reports, reputable press).

Write one complete, well-structured markdown report that fully answers the task. Start with a title and an executive
summary, organize the body under clear headings, compare and analyze (include tables where useful), state trends, tensions
and implications, and finish with a conclusion. Cite sources inline as markdown links, and end with a References list.
Do not mention the research process."""


async def run_single(prompt: str, trace) -> str:
    client = get_client()
    try:
        return await respond(client, SINGLE, prompt, tools=[WEB_SEARCH], trace=trace, agent="single", role="single")
    finally:
        await client.close()
