"""
CRM-Specific Span Attributes and Helpers.

Defines semantic conventions for CRM tracing spans.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Any, Optional

from opentelemetry import trace
from opentelemetry.trace import Span, Status, StatusCode


class AgentType(str, Enum):
    """Agent types in the CRM system."""
    CUGA = "cuga"
    LIGHTNING = "lightning"
    ORCHESTRATOR = "orchestrator"


class CRMAction(str, Enum):
    """CRM operation actions."""
    READ = "read"
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"
    CONVERT = "convert"
    VALIDATE = "validate"


@dataclass
class CRMSpanAttributes:
    """
    Semantic attributes for CRM spans.
    
    These follow OpenTelemetry semantic conventions extended for CRM operations.
    """
    
    # Agent attributes
    AGENT_NAME = "crm.agent.name"
    AGENT_TYPE = "crm.agent.type"
    AGENT_REASONING_MODE = "crm.agent.reasoning_mode"
    
    # Operation attributes
    OPERATION_NAME = "crm.operation.name"
    OPERATION_ACTION = "crm.operation.action"
    OPERATION_DRY_RUN = "crm.operation.dry_run"
    OPERATION_USER_CONFIRMED = "crm.operation.user_confirmed"
    
    # Entity attributes
    ENTITY_TYPE = "crm.entity.type"
    ENTITY_ID = "crm.entity.id"
    ENTITY_NAME = "crm.entity.name"
    ENTITIES_AFFECTED = "crm.entities.affected_count"
    
    # Query attributes
    QUERY_TABLES = "crm.query.tables"
    QUERY_FILTERS = "crm.query.filter_count"
    QUERY_LIMIT = "crm.query.limit"
    QUERY_ROW_COUNT = "crm.query.row_count"
    QUERY_EXECUTION_MS = "crm.query.execution_ms"
    
    # Validation attributes
    VALIDATION_PASSED = "crm.validation.passed"
    VALIDATION_ERRORS = "crm.validation.error_count"
    VALIDATION_WARNINGS = "crm.validation.warning_count"
    
    # Transaction attributes
    TRANSACTION_ID = "crm.transaction.id"
    TRANSACTION_ROLLBACK = "crm.transaction.rollback"
    
    # Routing attributes
    ROUTING_DECISION = "crm.routing.decision"
    ROUTING_CONFIDENCE = "crm.routing.confidence"


def create_agent_span(
    agent: AgentType,
    operation: str,
    entity_type: Optional[str] = None,
    entity_id: Optional[str] = None,
    action: Optional[CRMAction] = None,
    reasoning_mode: Optional[str] = None,
    dry_run: Optional[bool] = None,
) -> Span:
    """
    Create a span for an agent operation.
    
    Args:
        agent: The agent handling the operation
        operation: Operation name
        entity_type: CRM entity type
        entity_id: Entity ID
        action: CRM action type
        reasoning_mode: CUGA reasoning mode (fast/balanced/accurate)
        dry_run: Whether this is a dry-run preview
    
    Returns:
        OpenTelemetry Span
    """
    tracer = trace.get_tracer("agentic-crm")
    
    attributes = {
        CRMSpanAttributes.AGENT_NAME: agent.value,
        CRMSpanAttributes.AGENT_TYPE: "read" if agent == AgentType.CUGA else "write",
        CRMSpanAttributes.OPERATION_NAME: operation,
    }
    
    if entity_type:
        attributes[CRMSpanAttributes.ENTITY_TYPE] = entity_type
    if entity_id:
        attributes[CRMSpanAttributes.ENTITY_ID] = entity_id
    if action:
        attributes[CRMSpanAttributes.OPERATION_ACTION] = action.value
    if reasoning_mode:
        attributes[CRMSpanAttributes.AGENT_REASONING_MODE] = reasoning_mode
    if dry_run is not None:
        attributes[CRMSpanAttributes.OPERATION_DRY_RUN] = dry_run
    
    span = tracer.start_span(
        name=f"{agent.value}.{operation}",
        attributes=attributes,
    )
    
    return span


def create_db_span(
    operation: str,
    entity_type: str,
    action: CRMAction,
    tables: Optional[list[str]] = None,
) -> Span:
    """
    Create a span for a database operation.
    
    Args:
        operation: Database operation name
        entity_type: CRM entity type
        action: CRM action type
        tables: Tables involved in the query
    
    Returns:
        OpenTelemetry Span
    """
    tracer = trace.get_tracer("agentic-crm")
    
    attributes = {
        "db.system": "postgresql",
        "db.operation": operation,
        CRMSpanAttributes.ENTITY_TYPE: entity_type,
        CRMSpanAttributes.OPERATION_ACTION: action.value,
    }
    
    if tables:
        attributes[CRMSpanAttributes.QUERY_TABLES] = ",".join(tables)
    
    span = tracer.start_span(
        name=f"db.{operation}",
        attributes=attributes,
    )
    
    return span


def add_query_metrics(
    span: Span,
    row_count: int,
    execution_ms: float,
    limit: Optional[int] = None,
) -> None:
    """Add query execution metrics to a span."""
    span.set_attribute(CRMSpanAttributes.QUERY_ROW_COUNT, row_count)
    span.set_attribute(CRMSpanAttributes.QUERY_EXECUTION_MS, execution_ms)
    if limit:
        span.set_attribute(CRMSpanAttributes.QUERY_LIMIT, limit)


def add_validation_result(
    span: Span,
    passed: bool,
    error_count: int = 0,
    warning_count: int = 0,
) -> None:
    """Add validation results to a span."""
    span.set_attribute(CRMSpanAttributes.VALIDATION_PASSED, passed)
    span.set_attribute(CRMSpanAttributes.VALIDATION_ERRORS, error_count)
    span.set_attribute(CRMSpanAttributes.VALIDATION_WARNINGS, warning_count)


def add_transaction_info(
    span: Span,
    transaction_id: str,
    rollback: bool = False,
    affected_count: int = 0,
) -> None:
    """Add transaction information to a span."""
    span.set_attribute(CRMSpanAttributes.TRANSACTION_ID, transaction_id)
    span.set_attribute(CRMSpanAttributes.TRANSACTION_ROLLBACK, rollback)
    span.set_attribute(CRMSpanAttributes.ENTITIES_AFFECTED, affected_count)


def add_routing_decision(
    span: Span,
    decision: str,
    confidence: float,
) -> None:
    """Add routing decision to an orchestrator span."""
    span.set_attribute(CRMSpanAttributes.ROUTING_DECISION, decision)
    span.set_attribute(CRMSpanAttributes.ROUTING_CONFIDENCE, confidence)


def mark_span_error(span: Span, error: Exception) -> None:
    """Mark a span as errored with exception details."""
    span.set_status(Status(StatusCode.ERROR, str(error)))
    span.record_exception(error)


def mark_span_success(span: Span) -> None:
    """Mark a span as successful."""
    span.set_status(Status(StatusCode.OK))
