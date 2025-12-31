"""
Agentic CRM - Agent Implementations
====================================

Two-agent pattern with LangGraph orchestration:
- CUGA: Read-first agent for NL queries, summaries, exploratory analysis
- Lightning: Write agent for validated mutations with dry-run and confirmation
"""

from .orchestrator import CRMOrchestrator, run_crm_agent
from .state import CRMState, AgentType, OperationType
from .cuga import CUGAAgent, get_cuga_agent, CUGAResponse, ReasoningMode
from .lightning import LightningAgent, get_lightning_agent, LightningPayload, LightningResponse, ActionType

__all__ = [
    # Orchestrator
    "CRMOrchestrator",
    "run_crm_agent",
    "CRMState",
    "AgentType",
    "OperationType",
    # CUGA
    "CUGAAgent",
    "get_cuga_agent",
    "CUGAResponse",
    "ReasoningMode",
    # Lightning
    "LightningAgent",
    "get_lightning_agent",
    "LightningPayload",
    "LightningResponse",
    "ActionType",
]
