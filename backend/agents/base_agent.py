
import asyncio
import re

from backend.services.gemini_service import GeminiService
from backend.activity_logging.activity_logger import ActivityLogger
from backend.tools.tool_registry import tool_registry


_CALCULATOR_REQUEST = re.compile(
    r"^\s*(?:please\s+)?(?:calculate|compute)\s*:?\s*(.+?)\s*[?.]?\s*$",
    re.IGNORECASE
)


class BaseAgent:
    """
    Foundation for all agents.

    Each agent delegates text generation to GeminiService.
    """

    def __init__(
        self,
        name: str,
        role: str,
        instructions: str,
        gemini: GeminiService
    ):
        self.name = name
        self.role = role
        self.instructions = instructions
        self.gemini = gemini

    async def execute(
        self,
        task: str,
        context: str = "",
        execution_id=None
    ) -> dict:
        calculator_request = _CALCULATOR_REQUEST.match(task)

        if (
            execution_id is not None
            and not context.strip()
            and calculator_request
        ):
            expression = calculator_request.group(1).strip()
            result = await asyncio.to_thread(
                tool_registry.execute_logged,
                "calculator",
                arguments={"expression": expression},
                execution_id=execution_id,
                agent_name=self.name,
                activity_logger=ActivityLogger()
            )

            return {
                "agent_name": self.name,
                "role": self.role,
                "response": f"{expression} = {result}",
                "usage": {
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "total_tokens": 0,
                    "usage_source": "tool"
                }
            }

        prompt = f"""
Task:
{task}

Relevant context:
{context if context else "None"}

Complete your assigned responsibility.
Be accurate, concise and avoid repeating information.
Use clear headings and bullet points where appropriate.
"""

        result = await asyncio.to_thread(
            self.gemini.generate,
            prompt,
            self.instructions
        )

        return {
            "agent_name": self.name,
            "role": self.role,
            "response": result["text"],
            "usage": {
                "input_tokens": result["input_tokens"],
                "output_tokens": result["output_tokens"],
                "total_tokens": result["total_tokens"],
                "usage_source": result["usage_source"]
            }
        }
