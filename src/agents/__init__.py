"""
Agentic CRM - Agent Implementations
====================================

Two-agent pattern with LangGraph orchestration:
- CUGA: Read-first agent for NL queries, summaries, exploratory analysis
- Lightning: Write agent for validated mutations with dry-run and confirmation
"""

from .orchestrator import CRMOrchestrator, run_crm_agent
from .state import CRMState, AgentType, OperationType

__all__ = [
    "CRMOrchestrator",
    "run_crm_agent",
    "CRMState",
    "AgentType",
    "OperationType",
]
