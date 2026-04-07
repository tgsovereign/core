import httpx

from ..permissions import PermissionLevel
from ..registry import registry

TAVILY_SEARCH_URL = "https://api.tavily.com/search"


@registry.register(
    name="web_search",
    description=(
        "Search the internet for current information, news, articles, and data. "
        "Returns relevant web results with titles, URLs, and content snippets. "
        "Use this when you need up-to-date information that is not available in the conversation."
    ),
    permission=PermissionLevel.READ_ONLY,
    parameters={
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "The search query",
            },
            "max_results": {
                "type": "integer",
                "description": "Maximum number of results to return (default 5, max 10)",
            },
        },
        "required": ["query"],
    },
)
async def web_search(
    query: str,
    max_results: int = 5,
    tavily_api_key: str | None = None,
    **_kwargs,
) -> dict:
    if not tavily_api_key:
        return {"error": "Web search is not configured. Ask the admin to set a Tavily API key."}

    max_results = max(1, min(max_results, 10))

    async with httpx.AsyncClient(timeout=30) as http:
        resp = await http.post(
            TAVILY_SEARCH_URL,
            json={
                "api_key": tavily_api_key,
                "query": query,
                "max_results": max_results,
                "include_answer": True,
            },
        )
        resp.raise_for_status()
        data = resp.json()

    results = [
        {
            "title": r.get("title", ""),
            "url": r.get("url", ""),
            "content": r.get("content", ""),
        }
        for r in data.get("results", [])
    ]

    return {
        "answer": data.get("answer", ""),
        "results": results,
    }
