
import time
import uuid

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

# Backend imports
from backend.activity_logging.activity_logger import ActivityLogger
from backend.activity_logging.sanitization import sanitize_log_data

from backend.services.gemini_service import GeminiService

from backend.agents.requirement_agent import RequirementAgent
from backend.agents.architect_agent import ArchitectAgent

from backend.orchestrator.conversation import ConversationOrchestrator
from backend.orchestrator.round_robin import RoundRobinOrchestrator
from backend.orchestrator.selector import SelectorOrchestrator

from backend.tools.tool_registry import tool_registry


router = APIRouter(
    prefix="/api",
    tags=["Agent Execution"]
)

gemini = GeminiService()
activity_logger = ActivityLogger()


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
    execution_id: str | None = None
    agent_name: str = Field(
        default="Agent",
        min_length=1,
        max_length=100
    )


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
                task=request.task,
                execution_id=execution_id
            )

        elif request.mode == "round_robin":

            agents = [
                RequirementAgent(gemini),
                ArchitectAgent(gemini)
            ]

            orchestrator = RoundRobinOrchestrator(agents)

            result = await orchestrator.execute(
                task=request.task,
                rounds=request.rounds,
                execution_id=execution_id
            )

        elif request.mode == "selector":

            orchestrator = SelectorOrchestrator(gemini)

            result = await orchestrator.execute(
                task=request.task,
                execution_id=execution_id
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
                agent_name=event.get("agent_name"),
                action_name=event.get("action"),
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
        error_summary = sanitize_log_data(
            f"{type(exc).__name__}: {exc}"
        )

        try:
            activity_logger.log_event(
                execution_id=execution_id,
                event_type="execution_failed",
                details={
                    "error": error_summary,
                    "duration_ms": duration_ms
                },
                status="failed"
            )
        except Exception:
            pass

        raise HTTPException(
            status_code=500,
            detail=f"Agent execution failed: {error_summary}",
            headers={"X-Execution-ID": execution_id}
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

    execution_id = request.execution_id or str(uuid.uuid4())
    created_execution = request.execution_id is None
    start_time = time.perf_counter()

    try:
        if request.execution_id:
            execution = activity_logger.get_execution_details(
                execution_id
            )

            if execution is None:
                raise HTTPException(
                    status_code=404,
                    detail="Execution not found"
                )
        else:
            activity_logger.log_event(
                execution_id=execution_id,
                event_type="user_input",
                details={
                    "content": "Direct tool invocation",
                    "mode": "tool"
                },
                status="received"
            )

        result = tool_registry.execute_logged(
            request.tool_name,
            arguments=request.arguments,
            execution_id=execution_id,
            agent_name=request.agent_name,
            activity_logger=activity_logger
        )
        duration_ms = calculate_duration(start_time)

        if created_execution:
            activity_logger.log_event(
                execution_id=execution_id,
                event_type="execution_completed",
                details={
                    "mode": "tool",
                    "duration_ms": duration_ms,
                    "final_response": str(result)
                },
                status="completed",
                duration_ms=duration_ms
            )

        return {
            "execution_id": execution_id,
            "timestamp": current_timestamp(),
            "status": "completed",
            "result": result,
            "duration_ms": duration_ms,
            "events": activity_logger.get_events(execution_id)
        }

    except HTTPException:
        raise

    except (ValueError, TypeError) as exc:
        error_summary = sanitize_log_data(str(exc))

        if created_execution:
            activity_logger.log_event(
                execution_id=execution_id,
                event_type="execution_failed",
                details={
                    "error": error_summary,
                    "duration_ms": calculate_duration(start_time)
                },
                status="failed"
            )

        raise HTTPException(
            status_code=400,
            detail=error_summary,
            headers={"X-Execution-ID": execution_id}
        )

    except Exception as exc:
        error_summary = sanitize_log_data(str(exc))

        if created_execution:
            activity_logger.log_event(
                execution_id=execution_id,
                event_type="execution_failed",
                details={
                    "error": error_summary,
                    "duration_ms": calculate_duration(start_time)
                },
                status="failed"
            )

        raise HTTPException(
            status_code=500,
            detail=f"Tool execution failed: {error_summary}",
            headers={"X-Execution-ID": execution_id}
        )
