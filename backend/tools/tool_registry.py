
import time

from backend.activity_logging.activity_logger import ActivityLogger
from backend.activity_logging.sanitization import sanitize_log_data
from backend.tools.calculator import CalculatorTool


class ToolRegistry:

    def __init__(self):
        self.tools = {}

    def register(self, name: str, tool):
        if name in self.tools:
            raise ValueError(f"Tool already registered: {name}")

        self.tools[name] = tool

    def execute(self, name: str, **kwargs):

        if name not in self.tools:
            raise ValueError(f"Unknown tool: {name}")

        return self.tools[name].calculate(**kwargs)

    def execute_logged(
        self,
        name,
        *,
        arguments,
        execution_id,
        agent_name,
        activity_logger=None
    ):
        logger = activity_logger or ActivityLogger()
        safe_arguments = sanitize_log_data(arguments)

        logger.log_event(
            execution_id=execution_id,
            event_type="tool_call",
            agent_name=agent_name,
            action_name=name,
            status="running",
            details={
                "tool_name": name,
                "input": safe_arguments
            }
        )

        started_at = time.perf_counter()

        try:
            result = self.execute(name, **arguments)
        except Exception as exc:
            duration_ms = round(
                (time.perf_counter() - started_at) * 1000
            )
            error_summary = sanitize_log_data(
                f"{type(exc).__name__}: {exc}"
            )

            logger.log_event(
                execution_id=execution_id,
                event_type="tool_result",
                agent_name=agent_name,
                action_name=name,
                status="error",
                duration_ms=duration_ms,
                details={
                    "tool_name": name,
                    "error_summary": error_summary
                }
            )
            raise

        duration_ms = round(
            (time.perf_counter() - started_at) * 1000
        )

        logger.log_event(
            execution_id=execution_id,
            event_type="tool_result",
            agent_name=agent_name,
            action_name=name,
            status="success",
            duration_ms=duration_ms,
            details={
                "tool_name": name,
                "output": sanitize_log_data(result)
            }
        )

        return result

    def list_tools(self):
        return list(self.tools.keys())


tool_registry = ToolRegistry()
tool_registry.register("calculator", CalculatorTool())

