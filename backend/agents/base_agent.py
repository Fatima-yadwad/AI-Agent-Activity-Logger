
import asyncio

from backend.services.gemini_service import GeminiService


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
        context: str = ""
    ) -> dict:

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
