"""
OpenTelemetry Tracing Setup for Agentic CRM.

Configures distributed tracing for:
- CUGA agent operations (reads, summaries, suggestions)
- Lightning agent operations (writes, validations, confirmations)
- Database operations (queries, mutations)
- Orchestrator routing decisions
"""

import logging
from contextlib import contextmanager
from functools import wraps
from typing import Any, Callable, Optional

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import Status, StatusCode, Span

from ..config import get_config

logger = logging.getLogger(__name__)

# Global tracer instance
_tracer: Optional[trace.Tracer] = None


def setup_tracing(
    service_name: Optional[str] = None,
    otlp_endpoint: Optional[str] = None,
    enable_sensitive_data: bool = False,
) -> trace.Tracer:
    """
    Initialize OpenTelemetry tracing for the Agentic CRM system.
    
    Args:
        service_name: Service name for traces (default: from config)
        otlp_endpoint: OTLP collector endpoint (default: from config)
        enable_sensitive_data: Whether to capture prompts/completions
    
    Returns:
        Configured tracer instance
    """
    global _tracer
    
    config = get_config()
    
    if not config.tracing.enabled:
        logger.info("Tracing is disabled")
        _tracer = trace.get_tracer("agentic-crm-noop")
        return _tracer
    
    service_name = service_name or config.tracing.service_name
    otlp_endpoint = otlp_endpoint or config.tracing.otlp_endpoint
    
    # Create resource with service information
    resource = Resource.create({
        "service.name": service_name,
        "service.version": "0.1.0",
        "deployment.environment": "development",
        "crm.database": config.database.database,
        "crm.agents": "cuga,lightning",
    })
    
    # Set up tracer provider
    provider = TracerProvider(resource=resource)
    
    # Configure OTLP exporter (gRPC)
    otlp_exporter = OTLPSpanExporter(
        endpoint=otlp_endpoint,
        insecure=True,  # Use insecure for local development
    )
    
    # Add batch processor for efficient export
    provider.add_span_processor(BatchSpanProcessor(otlp_exporter))
    
    # Set as global tracer provider
    trace.set_tracer_provider(provider)
    
    # Get tracer instance
    _tracer = trace.get_tracer(
        instrumenting_module_name="agentic-crm",
        instrumenting_library_version="0.1.0",
    )
    
    logger.info(f"Tracing initialized: endpoint={otlp_endpoint}, service={service_name}")
    
    return _tracer


def get_tracer() -> trace.Tracer:
    """Get the configured tracer instance."""
    global _tracer
    if _tracer is None:
        _tracer = setup_tracing()
    return _tracer


@contextmanager
def trace_crm_operation(
    operation_name: str,
    agent: str,
    entity_type: Optional[str] = None,
    entity_id: Optional[str] = None,
    action: Optional[str] = None,
    attributes: Optional[dict[str, Any]] = None,
):
    """
    Context manager for tracing CRM operations.
    
    Args:
        operation_name: Name of the operation (e.g., "fetch_accounts")
        agent: Agent handling the operation ("cuga" or "lightning")
        entity_type: CRM entity type (account, contact, opportunity, etc.)
        entity_id: Entity ID being operated on
        action: Action type (read, create, update, delete)
        attributes: Additional span attributes
    
    Example:
        with trace_crm_operation(
            "update_opportunity_stage",
            agent="lightning",
            entity_type="opportunity",
            entity_id="opp-123",
            action="update"
        ) as span:
            result = await db.update_entity(...)
            span.set_attribute("crm.rows_affected", result.affected_rows)
    """
    tracer = get_tracer()
    
    # Build span attributes
    span_attributes = {
        "crm.agent": agent,
        "crm.operation": operation_name,
    }
    
    if entity_type:
        span_attributes["crm.entity_type"] = entity_type
    if entity_id:
        span_attributes["crm.entity_id"] = entity_id
    if action:
        span_attributes["crm.action"] = action
    if attributes:
        span_attributes.update(attributes)
    
    with tracer.start_as_current_span(
        name=f"crm.{agent}.{operation_name}",
        attributes=span_attributes,
    ) as span:
        try:
            yield span
            span.set_status(Status(StatusCode.OK))
        except Exception as e:
            span.set_status(Status(StatusCode.ERROR, str(e)))
            span.record_exception(e)
            raise


def trace_agent_operation(agent: str, operation: str):
    """
    Decorator for tracing agent operations.
    
    Args:
        agent: Agent name ("cuga" or "lightning")
        operation: Operation name
    
    Example:
        @trace_agent_operation("cuga", "handle_query")
        async def handle_query(self, intent: str) -> dict:
            ...
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            with trace_crm_operation(operation, agent=agent) as span:
                # Add function arguments as attributes (non-sensitive only)
                if "entity_type" in kwargs:
                    span.set_attribute("crm.entity_type", kwargs["entity_type"])
                if "entity_id" in kwargs:
                    span.set_attribute("crm.entity_id", str(kwargs["entity_id"]))
                
                result = await func(*args, **kwargs)
                
                # Add result attributes
                if hasattr(result, "row_count"):
                    span.set_attribute("crm.row_count", result.row_count)
                if hasattr(result, "success"):
                    span.set_attribute("crm.success", result.success)
                
                return result
        
        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            with trace_crm_operation(operation, agent=agent) as span:
                result = func(*args, **kwargs)
                return result
        
        # Return appropriate wrapper based on function type
        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper
    
    return decorator


def trace_db_operation(operation: str):
    """
    Decorator for tracing database operations.
    
    Example:
        @trace_db_operation("fetch_entities")
        async def fetch_entities(self, entity_type: str, ...) -> QueryResult:
            ...
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            tracer = get_tracer()
            
            entity_type = kwargs.get("entity_type", "unknown")
            
            with tracer.start_as_current_span(
                name=f"db.{operation}",
                attributes={
                    "db.system": "postgresql",
                    "db.operation": operation,
                    "crm.entity_type": entity_type,
                },
            ) as span:
                try:
                    result = await func(*args, **kwargs)
                    
                    # Add result metrics
                    if hasattr(result, "row_count"):
                        span.set_attribute("db.row_count", result.row_count)
                    if hasattr(result, "execution_time_ms"):
                        span.set_attribute("db.execution_time_ms", result.execution_time_ms)
                    
                    span.set_status(Status(StatusCode.OK))
                    return result
                except Exception as e:
                    span.set_status(Status(StatusCode.ERROR, str(e)))
                    span.record_exception(e)
                    raise
        
        return async_wrapper
    
    return decorator
