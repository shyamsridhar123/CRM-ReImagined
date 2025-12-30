"""
Agentic CRM System
==================

A two-agent pattern implementation for CRM operations:
- CUGA: Read-first agent for natural language Q&A, summaries, and exploratory queries
- Lightning: Write agent for structured mutations with validation and confirmation

Built with Microsoft Agent Framework and OpenTelemetry tracing.
"""

__version__ = "0.1.0"

# Observability setup
from .observability import setup_tracing, trace_crm_operation
from .config import get_config

__all__ = [
    "__version__",
    "setup_tracing",
    "trace_crm_operation",
    "get_config",
]
