from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from typing import Any

from openai import AsyncOpenAI

from .events import AssistantMessage, Done, Event, ToolCall, ToolResult
from .executor import execute_tool
from .permissions import PermissionLevel
from .registry import ToolRegistry

logger = logging.getLogger(__name__)

DEFAULT_MAX_ITERATIONS = 10


class Agent:
    """Infrastructure-agnostic LLM agentic loop.

    Handles the OpenAI Responses API ↔ tool-execution cycle.
    Yields ``Event`` objects so the caller can persist, stream, or
    transform them however it likes.
    """

    def __init__(
        self,
        openai_client: AsyncOpenAI,
        registry: ToolRegistry,
        *,
        model: str = "gpt-5-mini",
        max_iterations: int = DEFAULT_MAX_ITERATIONS,
    ) -> None:
        self.openai_client = openai_client
        self.registry = registry
        self.model = model
        self.max_iterations = max_iterations

    async def run(
        self,
        input_items: list[dict[str, Any]],
        permission_level: PermissionLevel,
        *,
        instructions: str | None = None,
        tool_context: dict[str, Any] | None = None,
    ) -> AsyncIterator[Event]:
        """Run the agentic loop, yielding events as they happen.

        Parameters
        ----------
        input_items:
            Conversation history in Responses API format.
        permission_level:
            Determines which tools the model can see / invoke.
        instructions:
            System prompt passed as the ``instructions`` parameter to
            the Responses API.
        tool_context:
            Extra keyword arguments forwarded to every tool function
            (e.g. ``{"client": telegram_client}``).
        """
        tools_schema = self.registry.get_openai_tools(permission_level)
        ctx = tool_context or {}

        for _ in range(self.max_iterations):
            response = await self.openai_client.responses.create(
                model=self.model,
                instructions=instructions,
                input=input_items,
                tools=tools_schema or None,
            )

            # Separate function calls from other output items
            function_calls = [
                item for item in response.output if item.type == "function_call"
            ]

            # --- No tool calls → final reply ---
            if not function_calls:
                yield Done(content=response.output_text or "")
                return

            # --- Append all output items to input for next turn ---
            for item in response.output:
                input_items.append(item.model_dump())

            tool_calls_for_event = [
                {
                    "type": "function_call",
                    "name": fc.name,
                    "arguments": fc.arguments,
                    "call_id": fc.call_id,
                }
                for fc in function_calls
            ]

            yield AssistantMessage(
                content=response.output_text or "",
                tool_calls=tool_calls_for_event,
            )

            # --- Execute each function call ---
            for fc in function_calls:
                fn_args = json.loads(fc.arguments)

                yield ToolCall(
                    call_id=fc.call_id,
                    tool_name=fc.name,
                    arguments=fn_args,
                )

                result = await execute_tool(
                    self.registry,
                    fc.name,
                    fn_args,
                    **ctx,
                )

                input_items.append(
                    {
                        "type": "function_call_output",
                        "call_id": fc.call_id,
                        "output": json.dumps(result),
                    }
                )

                yield ToolResult(
                    call_id=fc.call_id,
                    tool_name=fc.name,
                    arguments=fn_args,
                    result=result,
                )

        # Exhausted iterations
        yield Done(
            content="I've reached the maximum number of steps. Please try a simpler request.",
        )
