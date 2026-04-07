import inspect
import logging
from typing import Any

from .registry import ToolRegistry

logger = logging.getLogger(__name__)


def _filter_context(fn, context: dict[str, Any]) -> dict[str, Any]:
    """Return only the *context* keys that *fn* actually accepts.

    If the function has a ``**kwargs`` catch-all, all context is passed
    through unchanged.
    """
    sig = inspect.signature(fn)
    has_var_keyword = any(
        p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
    )
    if has_var_keyword:
        return context
    accepted = set(sig.parameters)
    return {k: v for k, v in context.items() if k in accepted}


async def execute_tool(
    registry: ToolRegistry,
    tool_name: str,
    arguments: dict[str, Any],
    **context: Any,
) -> dict[str, Any]:
    """Look up *tool_name* in *registry* and call it.

    Any extra ``**context`` keyword arguments (e.g. ``client=…``) are
    forwarded to the tool function alongside the parsed ``arguments``.
    Only context keys that the tool function actually accepts are passed.
    """
    tool = registry.get_tool(tool_name)
    if tool is None:
        return {"error": f"Unknown tool: {tool_name}"}

    try:
        filtered_ctx = _filter_context(tool.fn, context)
        result = await tool.fn(**filtered_ctx, **arguments)
        logger.info("Tool %s executed successfully", tool_name)
        return result
    except Exception as e:
        logger.exception("Tool %s failed", tool_name)
        return {"error": str(e)}
