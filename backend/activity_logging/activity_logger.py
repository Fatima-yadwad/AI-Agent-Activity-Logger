
import uuid

from datetime import datetime, timezone

from sqlalchemy import func

from backend.database.connection import SessionLocal
from backend.database.models import (
    Execution,
    ActivityLog,
    ExecutionMetric
)
from backend.activity_logging.sanitization import sanitize_log_data


class ActivityLogger:

    def __init__(self):
        pass

    def log_event(
        self,
        execution_id,
        event_type,
        agent_name=None,
        action_name=None,
        status="success",
        duration_ms=0,
        details=None
    ):
        db = SessionLocal()

        try:
            details = sanitize_log_data(details or {})

            valid_event_types = {
                "user_input",
                "agent_action",
                "tool_call",
                "tool_result",
                "execution_completed",
                "execution_failed"
            }

            if event_type not in valid_event_types:
                raise ValueError(
                    f"Invalid event type: {event_type}"
                )

            try:
                execution_uuid = uuid.UUID(str(execution_id))
            except (ValueError, TypeError, AttributeError):
                raise ValueError("Invalid execution ID")

            execution = (
                db.query(Execution)
                .filter(
                    Execution.execution_id == execution_uuid
                )
                .first()
            )

            if execution is None:
                execution = Execution(
                    execution_id=execution_uuid,
                    user_input=details.get(
                        "content",
                        details.get("task", "")
                    ),
                    execution_mode=details.get("mode", "tool"),
                    status="running",
                    started_at=datetime.now(timezone.utc)
                )

                db.add(execution)
                db.flush()

            if event_type == "user_input":
                execution.user_input = details.get(
                    "content",
                    details.get("task", execution.user_input)
                )

                execution.execution_mode = details.get(
                    "mode",
                    execution.execution_mode
                )

            activity = ActivityLog(
                execution_id=execution_uuid,
                event_type=event_type,
                agent_name=agent_name,
                action_name=action_name,
                status=status,
                duration_ms=duration_ms,
                details=details
            )

            db.add(activity)

            if event_type in (
                "execution_completed",
                "execution_failed"
            ):
                execution.status = (
                    "completed"
                    if event_type == "execution_completed"
                    else "failed"
                )

                execution.completed_at = datetime.now(timezone.utc)

                execution.final_response = details.get(
                    "final_response",
                    execution.final_response
                )

                usage = details.get("usage", {})

                metric = (
                    db.query(ExecutionMetric)
                    .filter(
                        ExecutionMetric.execution_id == execution_uuid
                    )
                    .first()
                )

                if metric is None:
                    metric = ExecutionMetric(
                        execution_id=execution_uuid
                    )
                    db.add(metric)

                metric.duration_ms = details.get(
                    "duration_ms",
                    duration_ms
                )

                metric.input_tokens = usage.get(
                    "input_tokens",
                    0
                )

                metric.output_tokens = usage.get(
                    "output_tokens",
                    0
                )

                metric.total_tokens = usage.get(
                    "total_tokens",
                    0
                )

                metric.agent_actions = (
                    db.query(func.count(ActivityLog.log_id))
                    .filter(
                        ActivityLog.execution_id == execution_uuid,
                        ActivityLog.event_type == "agent_action"
                    )
                    .scalar()
                    or 0
                )

                metric.tool_calls = (
                    db.query(func.count(ActivityLog.log_id))
                    .filter(
                        ActivityLog.execution_id == execution_uuid,
                        ActivityLog.event_type == "tool_call"
                    )
                    .scalar()
                    or 0
                )

                metric.agents_involved = len({
                    row[0]
                    for row in (
                        db.query(ActivityLog.agent_name)
                        .filter(
                            ActivityLog.execution_id == execution_uuid,
                            ActivityLog.agent_name.isnot(None)
                        )
                        .distinct()
                        .all()
                    )
                })

                metric.successful_calls = (
                    db.query(func.count(ActivityLog.log_id))
                    .filter(
                        ActivityLog.execution_id == execution_uuid,
                        ActivityLog.status.in_(
                            ["success", "completed"]
                        )
                    )
                    .scalar()
                    or 0
                )

                metric.failed_calls = (
                    db.query(func.count(ActivityLog.log_id))
                    .filter(
                        ActivityLog.execution_id == execution_uuid,
                        ActivityLog.status.in_(
                            ["failed", "error"]
                        )
                    )
                    .scalar()
                    or 0
                )

            db.commit()
            db.refresh(activity)

            return {
                "log_id": str(activity.log_id),
                "execution_id": str(activity.execution_id),
                "event_type": activity.event_type,
                "agent_name": activity.agent_name,
                "action_name": activity.action_name,
                "timestamp": (
                    activity.timestamp.isoformat()
                    if activity.timestamp
                    else None
                ),
                "status": activity.status,
                "duration_ms": activity.duration_ms,
                "details": activity.details
            }

        except Exception:
            db.rollback()
            raise

        finally:
            db.close()

    def get_events(self, execution_id=None, limit=100):
        db = SessionLocal()

        try:
            query = db.query(ActivityLog)

            if execution_id is not None:
                try:
                    execution_uuid = uuid.UUID(str(execution_id))
                except (ValueError, TypeError, AttributeError):
                    raise ValueError("Invalid execution ID")

                query = query.filter(
                    ActivityLog.execution_id == execution_uuid
                )

            events = (
                query
                .order_by(ActivityLog.timestamp.desc())
                .limit(limit)
                .all()
            )

            return [
                {
                    "log_id": str(event.log_id),
                    "execution_id": str(event.execution_id),
                    "event_type": event.event_type,
                    "agent_name": event.agent_name,
                    "action_name": event.action_name,
                    "timestamp": (
                        event.timestamp.isoformat()
                        if event.timestamp
                        else None
                    ),
                    "status": event.status,
                    "duration_ms": event.duration_ms,
                    "details": event.details
                }
                for event in events
            ]

        finally:
            db.close()

    def get_executions(self, limit=50):
        db = SessionLocal()

        try:
            executions = (
                db.query(Execution)
                .order_by(Execution.started_at.desc())
                .limit(limit)
                .all()
            )

            return [
                {
                    "execution_id": str(item.execution_id),
                    "user_input": item.user_input,
                    "execution_mode": item.execution_mode,
                    "final_response": item.final_response,
                    "status": item.status,
                    "started_at": (
                        item.started_at.isoformat()
                        if item.started_at
                        else None
                    ),
                    "completed_at": (
                        item.completed_at.isoformat()
                        if item.completed_at
                        else None
                    )
                }
                for item in executions
            ]

        finally:
            db.close()

    def get_execution_details(self, execution_id):
        db = SessionLocal()

        try:
            try:
                execution_uuid = uuid.UUID(str(execution_id))
            except (ValueError, TypeError, AttributeError):
                raise ValueError("Invalid execution ID")

            execution = (
                db.query(Execution)
                .filter(
                    Execution.execution_id == execution_uuid
                )
                .first()
            )

            if execution is None:
                return None

            return {
                "execution_id": str(execution.execution_id),
                "user_input": execution.user_input,
                "execution_mode": execution.execution_mode,
                "final_response": execution.final_response,
                "status": execution.status,
                "started_at": (
                    execution.started_at.isoformat()
                    if execution.started_at
                    else None
                ),
                "completed_at": (
                    execution.completed_at.isoformat()
                    if execution.completed_at
                    else None
                )
            }

        finally:
            db.close()

    def get_statistics(self):
        db = SessionLocal()

        try:
            total_executions = (
                db.query(func.count(Execution.execution_id))
                .scalar()
                or 0
            )

            total_events = (
                db.query(func.count(ActivityLog.log_id))
                .scalar()
                or 0
            )

            completed_executions = (
                db.query(func.count(Execution.execution_id))
                .filter(Execution.status == "completed")
                .scalar()
                or 0
            )

            failed_executions = (
                db.query(func.count(Execution.execution_id))
                .filter(Execution.status == "failed")
                .scalar()
                or 0
            )

            total_tool_calls = (
                db.query(func.count(ActivityLog.log_id))
                .filter(ActivityLog.event_type == "tool_call")
                .scalar()
                or 0
            )

            total_agent_actions = (
                db.query(func.count(ActivityLog.log_id))
                .filter(ActivityLog.event_type == "agent_action")
                .scalar()
                or 0
            )

            average_duration = (
                db.query(func.avg(ExecutionMetric.duration_ms))
                .scalar()
                or 0
            )

            return {
                "total_executions": total_executions,
                "total_events": total_events,
                "completed_executions": completed_executions,
                "failed_executions": failed_executions,
                "total_tool_calls": total_tool_calls,
                "total_agent_actions": total_agent_actions,
                "average_duration_ms": round(
                    float(average_duration),
                    2
                )
            }

        finally:
            db.close()
