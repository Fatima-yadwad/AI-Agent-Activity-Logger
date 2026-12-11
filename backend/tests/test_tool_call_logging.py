import pytest

from agents import base_agent
from agents.base_agent import BaseAgent
from services.gemini_service import GeminiService
from tools.calculator import CalculatorTool
from tools.tool_registry import ToolRegistry


class RecordingActivityLogger:

    def __init__(self):
        self.events = []

    def log_event(self, **event):
        self.events.append(event)
        return event


@pytest.mark.anyio
async def test_agent_calculator_call_is_logged(monkeypatch):
    registry = ToolRegistry()
    registry.register("calculator", CalculatorTool())
    logger = RecordingActivityLogger()

    monkeypatch.setattr(base_agent, "tool_registry", registry)
    monkeypatch.setattr(
        base_agent,
        "ActivityLogger",
        lambda: logger
    )

    agent = BaseAgent(
        name="Calculator Agent",
        role="Calculation",
        instructions="Calculate requested expressions.",
        gemini=GeminiService()
    )

    result = await agent.execute(
        task="Calculate 5 * 200",
        execution_id="execution-test"
    )

    assert result["response"] == "5 * 200 = 1000"
    assert [event["event_type"] for event in logger.events] == [
        "tool_call",
        "tool_result"
    ]
    assert all(
        event["execution_id"] == "execution-test"
        for event in logger.events
    )
    assert all(
        event["agent_name"] == "Calculator Agent"
        for event in logger.events
    )
    assert logger.events[0]["details"]["input"] == {
        "expression": "5 * 200"
    }
    assert logger.events[1]["details"]["output"] == 1000
    assert logger.events[1]["duration_ms"] >= 0


def test_failed_tool_call_records_error_summary():
    class FailingTool:

        def calculate(self, **_kwargs):
            raise ValueError("Invalid mathematical expression.")

    registry = ToolRegistry()
    registry.register("failing", FailingTool())
    logger = RecordingActivityLogger()

    with pytest.raises(ValueError, match="Invalid mathematical expression"):
        registry.execute_logged(
            "failing",
            arguments={"expression": "1 / 0"},
            execution_id="execution-test",
            agent_name="Calculator Agent",
            activity_logger=logger
        )

    assert [event["event_type"] for event in logger.events] == [
        "tool_call",
        "tool_result"
    ]
    assert logger.events[1]["status"] == "error"
    assert "Invalid mathematical expression" in (
        logger.events[1]["details"]["error_summary"]
    )
    assert logger.events[1]["duration_ms"] >= 0


def test_tool_event_sanitizes_credentials_and_private_reasoning():
    class EchoTool:

        def calculate(self, **_kwargs):
            return "done"

    registry = ToolRegistry()
    registry.register("echo", EchoTool())
    logger = RecordingActivityLogger()

    registry.execute_logged(
        "echo",
        arguments={
            "api_key": "do-not-log",
            "reasoning": "private reasoning",
            "input_tokens": 10,
            "token_count": 1,
            "value": "safe"
        },
        execution_id="execution-test",
        agent_name="Test Agent",
        activity_logger=logger
    )

    assert logger.events[0]["details"]["input"] == {
        "api_key": "[REDACTED]",
        "reasoning": "[OMITTED]",
        "input_tokens": 10,
        "token_count": 1,
        "value": "safe"
    }
