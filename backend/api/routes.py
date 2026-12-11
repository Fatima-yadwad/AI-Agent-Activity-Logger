
import time
import uuid

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

# Backend imports
from backend.activity_logging.activity_logger import ActivityLogger

from backend.services.gemini_service import GeminiService

from backend.agents.requirement_agent import RequirementAgent
from backend.agents.architect_agent import ArchitectAgent

from backend.orchestrator.conversation import ConversationOrchestrator
from backend.orchestrator.round_robin import RoundRobinOrchestrator
from backend.orchestrator.selector import SelectorOrchestrator

from backend.tools.calculator import CalculatorTool
from backend.tools.tool_registry import ToolRegistry


router = APIRouter(
    prefix="/api",
    tags=["Agent Execution"]
)

gemini = GeminiService()
activity_logger = ActivityLogger()

tool_registry = ToolRegistry()
tool_registry.register("calculator", CalculatorTool())


class ExecuteRequest(BaseModel):
    task: str = Field(
        min_length=1,
        max_length=10000
    )

    mode: Literal[
        "conversation",
        "round_robin",
        "selector"
    ] = "conversation"

    rounds: int = Field(
        default=1,
        ge=1,
        le=10
    )


class ToolExecuteRequest(BaseModel):
    tool_name: str = Field(min_length=1)
    arguments: dict = Field(default_factory=dict)


def current_timestamp():
    return datetime.now(timezone.utc).isoformat()


def calculate_duration(start_time):
    return round(
        (time.perf_counter() - start_time) * 1000,
        2
    )


@router.post("/execute")
async def execute_agent(request: ExecuteRequest):

    execution_id = str(uuid.uuid4())
    timestamp = current_timestamp()
    start_time = time.perf_counter()

    try:
        activity_logger.log_event(
            execution_id=execution_id,
            event_type="user_input",
            details={
                "content": request.task,
                "mode": request.mode,
                "rounds": request.rounds
            },
            status="received"
        )

        if request.mode == "conversation":

            orchestrator = ConversationOrchestrator(gemini)

            result = await orchestrator.execute(
                task=request.task
            )

        elif request.mode == "round_robin":

            agents = [
                RequirementAgent(gemini),
                ArchitectAgent(gemini)
            ]

            orchestrator = RoundRobinOrchestrator(agents)

            result = await orchestrator.execute(
                task=request.task,
                rounds=request.rounds
            )

        elif request.mode == "selector":

            orchestrator = SelectorOrchestrator(gemini)

            result = await orchestrator.execute(
                task=request.task
            )

        else:
            raise HTTPException(
                status_code=400,
                detail="Unsupported execution mode"
            )

        for event in result["events"]:

            activity_logger.log_event(
                execution_id=execution_id,
                event_type="agent_action",
                details=event,
                status=event.get("status", "completed")
            )

        duration_ms = calculate_duration(start_time)
        usage = result["usage"]

        final_response = "\n\n".join(
            f"{item.get('agent_name', 'Agent')}\n"
            f"{item.get('response', '')}"
            for item in result["results"]
        )

        activity_logger.log_event(
            execution_id=execution_id,
            event_type="execution_completed",
            details={
                "mode": request.mode,
                "duration_ms": duration_ms,
                "total_tokens": usage["total_tokens"],
                "usage": usage,
                "final_response": final_response
            },
            status="completed"
        )

        events = activity_logger.get_events(execution_id)

        return {
            "execution_id": execution_id,
            "timestamp": timestamp,
            "task": request.task,
            "mode": request.mode,
            "status": "completed",
            "duration_ms": duration_ms,
            "results": result["results"],
            "events": events,
            "usage": usage
        }

    except HTTPException:
        raise

    except Exception as exc:

        duration_ms = calculate_duration(start_time)

        try:
            activity_logger.log_event(
                execution_id=execution_id,
                event_type="execution_failed",
                details={
                    "error": str(exc),
                    "duration_ms": duration_ms
                },
                status="failed"
            )
        except Exception:
            pass

        raise HTTPException(
            status_code=500,
            detail=f"Agent execution failed: {str(exc)}"
        )


@router.get("/executions")
def get_executions():
    return activity_logger.get_executions()


@router.get("/executions/{execution_id}")
def get_execution_details(execution_id: str):

    try:
        result = activity_logger.get_execution_details(
            execution_id
        )

    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid execution ID"
        )

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Execution not found"
        )

    return result


@router.get("/executions/{execution_id}/logs")
def get_execution_logs(execution_id: str):

    try:
        return activity_logger.get_events(execution_id)

    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid execution ID"
        )


@router.get("/logs")
def get_activity_logs(
    execution_id: str | None = Query(default=None)
):

    try:
        events = activity_logger.get_events(execution_id)

    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid execution ID"
        )

    return {
        "total_events": len(events),
        "events": events
    }


@router.get("/statistics")
def get_execution_statistics():
    return activity_logger.get_statistics()


@router.get("/tools")
def list_tools():
    return {
        "tools": tool_registry.list_tools()
    }


@router.post("/tools/execute")
def execute_tool(request: ToolExecuteRequest):

    execution_id = str(uuid.uuid4())
    start_time = time.perf_counter()

    try:
        result = tool_registry.execute(
            request.tool_name,
            **request.arguments
        )

        duration_ms = calculate_duration(start_time)

        activity_logger.log_event(
            execution_id=execution_id,
            event_type="tool_call",
            details={
                "tool_name": request.tool_name,
                "arguments": request.arguments,
                "result": result,
                "duration_ms": duration_ms
            },
            status="completed"
        )

        return {
            "execution_id": execution_id,
            "timestamp": current_timestamp(),
            "status": "completed",
            "result": result,
            "duration_ms": duration_ms,
            "events": activity_logger.get_events(execution_id)
        }

    except (ValueError, TypeError) as exc:

        raise HTTPException(
            status_code=400,
            detail=str(exc)
        )

    except Exception as exc:

        raise HTTPException(
            status_code=500,
            detail=f"Tool execution failed: {str(exc)}"
        )