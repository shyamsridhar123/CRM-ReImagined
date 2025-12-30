"""
CRM Agent State Management
===========================

Defines the state schema for LangGraph orchestration.
State flows through the graph as agents process requests.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel


class AgentType(str, Enum):
    """Agent types in the CRM system."""
    CUGA = "cuga"
    LIGHTNING = "lightning"
    ROUTER = "router"


class OperationType(str, Enum):
    """CRM operation types."""
    READ = "read"
    WRITE = "write"
    SEARCH = "search"
    SUMMARIZE = "summarize"
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"
    CONVERT = "convert"


class EntityType(str, Enum):
    """CRM entity types."""
    ACCOUNT = "account"
    CONTACT = "contact"
    LEAD = "lead"
    OPPORTUNITY = "opportunity"
    QUOTE = "quote"
    ACTIVITY = "activity"
    CASE = "case"
    CAMPAIGN = "campaign"
    UNKNOWN = "unknown"


class CRMState(BaseModel):
    """
    State object that flows through the LangGraph.
    
    This maintains context across agent nodes and enables
    conditional routing based on operation type.
    """
    
    # Input
    user_query: str
    user_context: dict[str, Any] = field(default_factory=dict)
    
    # Routing decision
    selected_agent: Optional[AgentType] = None
    operation_type: Optional[OperationType] = None
    entity_type: Optional[EntityType] = None
    entity_ids: list[str] = field(default_factory=list)
    
    # Processing state
    is_ambiguous: bool = False
    disambiguation_options: list[str] = field(default_factory=list)
    requires_confirmation: bool = False
    user_confirmed: bool = False
    
    # Write operation state
    dry_run: bool = True
    dry_run_preview: Optional[dict[str, Any]] = None
    validation_passed: bool = False
    validation_errors: list[str] = field(default_factory=list)
    
    # Results
    query_result: Optional[dict[str, Any]] = None
    write_result: Optional[dict[str, Any]] = None
    agent_response: str = ""
    citations: list[dict[str, Any]] = field(default_factory=list)
    
    # Guardrails
    guardrails_applied: list[str] = field(default_factory=list)
    pii_redacted: bool = False
    
    # Tracing
    trace_id: Optional[str] = None
    execution_steps: list[dict[str, Any]] = field(default_factory=list)
    
    # Error handling
    error: Optional[str] = None
    retry_count: int = 0
    max_retries: int = 3

    class Config:
        use_enum_values = True


def classify_operation(query: str) -> tuple[OperationType, EntityType]:
    """
    Classify a user query into operation and entity types.
    
    This is a simple keyword-based classifier. In production,
    use an LLM for more accurate classification.
    """
    query_lower = query.lower()
    
    # Operation classification
    write_keywords = ["create", "add", "update", "change", "modify", "delete", "remove", "move", "set", "mark", "convert"]
    read_keywords = ["show", "get", "find", "list", "what", "who", "tell", "display", "search"]
    summarize_keywords = ["summarize", "summary", "overview", "report", "analyze"]
    
    operation = OperationType.READ  # Default
    
    for keyword in write_keywords:
        if keyword in query_lower:
            if "create" in query_lower or "add" in query_lower:
                operation = OperationType.CREATE
            elif "update" in query_lower or "change" in query_lower or "modify" in query_lower or "move" in query_lower or "set" in query_lower:
                operation = OperationType.UPDATE
            elif "delete" in query_lower or "remove" in query_lower:
                operation = OperationType.DELETE
            elif "convert" in query_lower:
                operation = OperationType.CONVERT
            else:
                operation = OperationType.WRITE
            break
    
    for keyword in summarize_keywords:
        if keyword in query_lower:
            operation = OperationType.SUMMARIZE
            break
    
    for keyword in read_keywords:
        if keyword in query_lower and operation == OperationType.READ:
            if "search" in query_lower or "find" in query_lower:
                operation = OperationType.SEARCH
            break
    
    # Entity classification
    entity_keywords = {
        EntityType.ACCOUNT: ["account", "company", "organization", "customer"],
        EntityType.CONTACT: ["contact", "person", "people"],
        EntityType.LEAD: ["lead", "prospect"],
        EntityType.OPPORTUNITY: ["opportunity", "deal", "pipeline", "opp"],
        EntityType.QUOTE: ["quote", "proposal", "pricing"],
        EntityType.ACTIVITY: ["activity", "task", "call", "meeting", "email", "interaction"],
        EntityType.CASE: ["case", "ticket", "support", "issue"],
        EntityType.CAMPAIGN: ["campaign", "marketing"],
    }
    
    entity = EntityType.UNKNOWN
    for entity_type, keywords in entity_keywords.items():
        for keyword in keywords:
            if keyword in query_lower:
                entity = entity_type
                break
        if entity != EntityType.UNKNOWN:
            break
    
    return operation, entity


def should_use_lightning(state: CRMState) -> bool:
    """Determine if Lightning agent should handle the request."""
    write_operations = {
        OperationType.WRITE,
        OperationType.CREATE,
        OperationType.UPDATE,
        OperationType.DELETE,
        OperationType.CONVERT,
    }
    return state.operation_type in write_operations


def should_use_cuga(state: CRMState) -> bool:
    """Determine if CUGA agent should handle the request."""
    read_operations = {
        OperationType.READ,
        OperationType.SEARCH,
        OperationType.SUMMARIZE,
    }
    return state.operation_type in read_operations
