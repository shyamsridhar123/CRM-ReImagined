"""
Observability Module for Agentic CRM
=====================================

Provides OpenTelemetry tracing, metrics, and logging for the two-agent system.
Traces flow through CUGA (read) and Lightning (write) operations.
"""

from .tracing import setup_tracing, get_tracer, trace_crm_operation
from .spans import CRMSpanAttributes, create_agent_span, create_db_span

__all__ = [
    "setup_tracing",
    "get_tracer", 
    "trace_crm_operation",
    "CRMSpanAttributes",
    "create_agent_span",
    "create_db_span",
]
