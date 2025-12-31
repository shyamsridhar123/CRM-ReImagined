"""
LangGraph Orchestrator for CRM Agents
======================================

Routes requests between CUGA (read) and Lightning (write) agents.
Skills (SKILL.md files) are injected as prompts to guide agent behavior.

Graph Structure:
    START → router → (cuga | lightning) → guardrails → END

How it works:
    1. Router classifies query as read or write
    2. Selects appropriate skill based on operation + entity
    3. Injects skill content as system prompt to agent
    4. Agent uses database tools to execute
    5. Guardrails validate the response
"""

import logging
import os
from typing import Any, Literal

from langchain_openai import AzureChatOpenAI
from langgraph.graph import END, START, StateGraph
from dotenv import load_dotenv

from .state import (
    AgentType,
    CRMState,
    EntityType,
    OperationType,
    classify_operation,
    should_use_lightning,
)
from .cuga import get_cuga_agent, CUGAResponse
from .lightning import get_lightning_agent, LightningPayload, ActionType
from ..skills.loader import get_skill_for_operation
from ..utils import run_sync
from ..config import get_config

load_dotenv()
logger = logging.getLogger(__name__)

_config = get_config()


# =============================================================================
# LLM Configuration
# =============================================================================


def get_llm() -> AzureChatOpenAI:
    """Get Azure OpenAI LLM instance."""
    return AzureChatOpenAI(
        azure_deployment=os.getenv("AZURE_OPENAI_DEPLOYMENT_NAME", "gpt-4o"),
        azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
        api_key=os.getenv("AZURE_OPENAI_API_KEY"),
        api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-12-01-preview"),
        temperature=0,
    )


# =============================================================================
# Graph Nodes
# =============================================================================


def router_node(state: CRMState) -> CRMState:
    """
    Router node - classifies intent and selects agent + skill.
    """
    logger.info(f"Router: Processing query: {state.user_query[:50]}...")
    
    operation, entity = classify_operation(state.user_query)
    state.operation_type = operation
    state.entity_type = entity
    
    # Select agent and skill
    if should_use_lightning(state):
        state.selected_agent = AgentType.LIGHTNING
        state.dry_run = True
        state.requires_confirmation = True
    else:
        state.selected_agent = AgentType.CUGA
        state.dry_run = False
        state.requires_confirmation = False
    
    # Get the appropriate skill
    op_str = operation.value if operation else "read"
    entity_str = entity.value if entity else "unknown"
    skill_name, skill_content = get_skill_for_operation(op_str, entity_str)
    
    state.execution_steps.append({
        "node": "router",
        "operation": op_str,
        "entity": entity_str,
        "selected_agent": state.selected_agent.value,
        "skill": skill_name,
    })
    
    # Store skill in context for agent nodes
    state.user_context = state.user_context or {}
    state.user_context["_skill_name"] = skill_name
    state.user_context["_skill_content"] = skill_content
    
    logger.info(f"Router: {state.selected_agent} / skill={skill_name}")
    return state


def cuga_node(state: CRMState) -> CRMState:
    """
    CUGA agent - handles READ operations.
    
    Uses the proper CUGA agent implementation with:
    - Reasoning modes (fast/balanced/accurate)
    - Grounded answers with entity citations
    - PII redaction
    - Disambiguation handling
    """
    logger.info(f"CUGA: {state.operation_type} on {state.entity_type}")
    
    # Get CUGA agent
    cuga = get_cuga_agent()
    
    # Build entity hints from context
    entity_hints = {}
    if state.user_context:
        if state.user_context.get("account_id"):
            entity_hints["account_id"] = state.user_context["account_id"]
        if state.user_context.get("account_name"):
            entity_hints["account_name"] = state.user_context["account_name"]
    
    # Determine allowed tables based on entity type
    allowed_tables = None
    if state.entity_type:
        table_map = {
            EntityType.ACCOUNT: ["accounts", "contacts", "opportunities"],
            EntityType.CONTACT: ["contacts", "accounts"],
            EntityType.OPPORTUNITY: ["opportunities", "accounts", "quotes"],
            EntityType.LEAD: ["leads", "touchpoints"],
            EntityType.QUOTE: ["quotes", "quote_line_items", "opportunities"],
            EntityType.ACTIVITY: ["activities", "accounts", "contacts"],
        }
        allowed_tables = table_map.get(state.entity_type)
    
    # Execute CUGA query
    try:
        # Get skill content for agent context
        skill_content = state.user_context.get("_skill_content", "") if state.user_context else ""
        
        response: CUGAResponse = run_sync(
            cuga.process(
                query=state.user_query,
                entity_hints=entity_hints,
                allowed_tables=allowed_tables,
                skill_prompt=skill_content,
            )
        )
        
        # Store response
        state.agent_response = response.grounded_answer
        
        # Handle disambiguation
        if response.disambiguation_needed:
            state.execution_steps.append({
                "node": "cuga",
                "status": "disambiguation_needed",
                "options": response.disambiguation_options,
            })
        else:
            state.execution_steps.append({
                "node": "cuga",
                "status": "success",
                "cited_entities": [e.to_dict() for e in response.cited_entities],
                "confidence": response.confidence,
                "sql": response.sql_executed,
            })
        
        # Store proposed actions for potential Lightning handoff
        if response.proposed_actions:
            state.user_context = state.user_context or {}
            state.user_context["proposed_actions"] = [
                a.to_dict() for a in response.proposed_actions
            ]
    
    except ConnectionError as e:
        logger.error(f"CUGA database connection error: {e}", exc_info=True)
        state.agent_response = "Unable to connect to the database. Please try again later."
        state.execution_steps.append({
            "node": "cuga",
            "status": "error",
            "error": "database_connection_error",
            "details": str(e),
        })
    except ValueError as e:
        logger.error(f"CUGA validation error: {e}", exc_info=True)
        state.agent_response = f"Invalid query: {str(e)}"
        state.execution_steps.append({
            "node": "cuga",
            "status": "error",
            "error": "validation_error",
            "details": str(e),
        })
    except Exception as e:
        logger.error(f"CUGA unexpected error: {e}", exc_info=True)
        state.agent_response = "An unexpected error occurred while processing your query."
        state.execution_steps.append({
            "node": "cuga",
            "status": "error",
            "error": "unexpected_error",
            "details": str(e),
        })
    
    # Guardrails
    state.guardrails_applied.append("pii_redacted")
    state.pii_redacted = True
    
    return state


def lightning_node(state: CRMState) -> CRMState:
    """
    Lightning agent - handles WRITE operations.
    
    Uses the proper Lightning agent implementation with:
    - Dry-run preview before execution
    - Validation (FK, enum, range, stage transitions)
    - User confirmation required
    - Atomic transactions with rollback
    """
    # Handle both dict and CRMState (LangGraph serializes to dict)
    if isinstance(state, dict):
        operation_type = state.get("operation_type")
        entity_type = state.get("entity_type")
        user_query = state.get("user_query", "")
        user_context = state.get("user_context", {})
    else:
        operation_type = state.operation_type.value if hasattr(state.operation_type, 'value') else state.operation_type
        entity_type = state.entity_type.value if hasattr(state.entity_type, 'value') else state.entity_type
        user_query = state.user_query
        user_context = state.user_context or {}
    
    logger.info(f"Lightning: {operation_type} on {entity_type}")
    
    # Get Lightning agent
    lightning = get_lightning_agent()
    
    # Map operation type to action type
    action_map = {
        "create": ActionType.CREATE,
        "update": ActionType.UPDATE,
        "delete": ActionType.DELETE,
        "convert": ActionType.CONVERT,
        OperationType.CREATE: ActionType.CREATE,
        OperationType.UPDATE: ActionType.UPDATE,
        OperationType.DELETE: ActionType.DELETE,
        OperationType.CONVERT: ActionType.CONVERT,
    }
    
    action = action_map.get(operation_type, ActionType.UPDATE)
    
    # Check if this is a lead conversion
    if entity_type in ("lead", EntityType.LEAD) and "convert" in user_query.lower():
        action = ActionType.CONVERT
    
    # Get target_id from context if provided
    target_id = user_context.get("entity_id") or user_context.get("target_id") if user_context else None
    
    # Build payload from query
    entity_str = entity_type if isinstance(entity_type, str) else (entity_type.value if entity_type else None)
    payload = lightning.parse_query(
        query=user_query,
        entity_type=entity_str,
    )
    
    if not payload:
        # Fallback: create basic payload with target_id from context
        payload = LightningPayload(
            action=action,
            entity=entity_str or "unknown",
            target_id=target_id,
            changes=user_context or {},
            validation={"dry_run": True, "require_confirmation": True},
        )
    elif not payload.target_id and target_id:
        # Inject target_id from context if not parsed
        payload.target_id = target_id
    
    # Check if user has already confirmed
    user_confirmed = user_context.get("user_confirmed", False) if user_context else False
    
    # Get skill content for agent context
    skill_content = user_context.get("_skill_content", "") if user_context else ""
    
    # Execute Lightning operation
    try:
        response = run_sync(
            lightning.execute(payload, user_confirmed=user_confirmed, skill_prompt=skill_content)
        )
        
        # Update state (handle both dict and object)
        if isinstance(state, dict):
            state["agent_response"] = response.format_response()
            state["validation_passed"] = response.validation_passed
            state["validation_errors"] = response.validation_errors
            state.setdefault("execution_steps", []).append({
                "node": "lightning",
                "status": response.status.value,
                "action": response.action,
                "entity": response.entity,
                "affected_ids": response.affected_ids,
                "awaiting_confirmation": response.awaiting_confirmation,
            })
            if response.would_affect:
                state["dry_run_preview"] = response.would_affect
            state.setdefault("guardrails_applied", []).extend(["dry_run_shown", "confirmation_requested", "validation_checked"])
            state["requires_confirmation"] = True
        else:
            state.agent_response = response.format_response()
            state.validation_passed = response.validation_passed
            state.validation_errors = response.validation_errors
            state.execution_steps.append({
                "node": "lightning",
                "status": response.status.value,
                "action": response.action,
                "entity": response.entity,
                "affected_ids": response.affected_ids,
                "awaiting_confirmation": response.awaiting_confirmation,
            })
            if response.would_affect:
                state.dry_run_preview = response.would_affect
            state.guardrails_applied.extend(["dry_run_shown", "confirmation_requested", "validation_checked"])
            state.requires_confirmation = True
        
    except ConnectionError as e:
        logger.error(f"Lightning database connection error: {e}", exc_info=True)
        error_msg = "Unable to connect to the database for write operation."
        if isinstance(state, dict):
            state["agent_response"] = error_msg
            state["validation_passed"] = False
            state.setdefault("execution_steps", []).append({
                "node": "lightning",
                "status": "error",
                "error": "database_connection_error",
                "details": str(e),
            })
        else:
            state.agent_response = error_msg
            state.validation_passed = False
            state.execution_steps.append({
                "node": "lightning",
                "status": "error",
                "error": "database_connection_error",
                "details": str(e),
            })
    except ValueError as e:
        logger.error(f"Lightning validation error: {e}", exc_info=True)
        error_msg = f"Validation failed: {str(e)}"
        if isinstance(state, dict):
            state["agent_response"] = error_msg
            state["validation_passed"] = False
            state.setdefault("execution_steps", []).append({
                "node": "lightning",
                "status": "error",
                "error": "validation_error",
                "details": str(e),
            })
        else:
            state.agent_response = error_msg
            state.validation_passed = False
            state.execution_steps.append({
                "node": "lightning",
                "status": "error",
                "error": "validation_error",
                "details": str(e),
            })
    except Exception as e:
        logger.error(f"Lightning unexpected error: {e}", exc_info=True)
        error_msg = "An unexpected error occurred during write operation."
        if isinstance(state, dict):
            state["agent_response"] = error_msg
            state["validation_passed"] = False
            state.setdefault("execution_steps", []).append({
                "node": "lightning",
                "status": "error",
                "error": "unexpected_error",
                "details": str(e),
            })
        else:
            state.agent_response = error_msg
            state.validation_passed = False
            state.execution_steps.append({
                "node": "lightning",
                "status": "error",
                "error": "unexpected_error",
                "details": str(e),
            })
    
    return state


def guardrails_node(state: CRMState) -> CRMState:
    """
    Guardrails node - applies final security checks.
    
    Ensures PII is redacted, confirmations are requested,
    and all validation passed.
    """
    logger.info("Guardrails: Applying final checks")
    
    # Verify guardrails were applied
    required_guardrails = []
    
    if state.selected_agent == AgentType.CUGA:
        required_guardrails.append("pii_redacted")
    
    if state.selected_agent == AgentType.LIGHTNING:
        required_guardrails.extend(["dry_run_shown", "confirmation_requested"])
    
    missing = set(required_guardrails) - set(state.guardrails_applied)
    if missing:
        logger.warning(f"Guardrails: Missing guardrails: {missing}")
        state.validation_errors.extend([f"Missing guardrail: {g}" for g in missing])
    
    state.validation_passed = len(state.validation_errors) == 0
    
    state.execution_steps.append({
        "node": "guardrails",
        "guardrails_applied": state.guardrails_applied,
        "validation_passed": state.validation_passed,
    })
    
    return state


# =============================================================================
# Routing Logic
# =============================================================================


def route_to_agent(state: CRMState) -> Literal["cuga", "lightning"]:
    """Determine which agent to route to based on state."""
    if state.selected_agent == AgentType.LIGHTNING:
        return "lightning"
    return "cuga"


# =============================================================================
# Graph Construction
# =============================================================================


def build_crm_graph() -> StateGraph:
    """
    Build the LangGraph for CRM orchestration.
    
    Graph:
        START → router → (cuga | lightning) → guardrails → END
    """
    # Create graph with CRMState
    graph = StateGraph(CRMState)
    
    # Add nodes
    graph.add_node("router", router_node)
    graph.add_node("cuga", cuga_node)
    graph.add_node("lightning", lightning_node)
    graph.add_node("guardrails", guardrails_node)
    
    # Add edges
    graph.add_edge(START, "router")
    graph.add_conditional_edges(
        "router",
        route_to_agent,
        {
            "cuga": "cuga",
            "lightning": "lightning",
        }
    )
    graph.add_edge("cuga", "guardrails")
    graph.add_edge("lightning", "guardrails")
    graph.add_edge("guardrails", END)
    
    return graph.compile()


# =============================================================================
# Public Interface
# =============================================================================


class CRMOrchestrator:
    """
    Main orchestrator for the CRM agent system.
    
    Usage:
        orchestrator = CRMOrchestrator()
        result = await orchestrator.process("Tell me about Acme Corp")
    """
    
    def __init__(self):
        self.graph = build_crm_graph()
    
    def process(self, query: str, context: dict[str, Any] = None) -> CRMState:
        """
        Process a user query through the agent graph.
        
        Args:
            query: User's natural language query
            context: Optional context (entity hints, filters, etc.)
        
        Returns:
            Final CRMState with agent response and metadata
        """
        initial_state = CRMState(
            user_query=query,
            user_context=context or {},
        )
        
        # Run the graph
        final_state = self.graph.invoke(initial_state)
        
        return final_state
    
    async def aprocess(self, query: str, context: dict[str, Any] = None) -> CRMState:
        """Async version of process."""
        initial_state = CRMState(
            user_query=query,
            user_context=context or {},
        )
        
        final_state = await self.graph.ainvoke(initial_state)
        
        return final_state


def run_crm_agent(query: str, context: dict[str, Any] = None) -> dict[str, Any]:
    """
    Convenience function to run a CRM query.
    
    Returns a simplified response dict.
    """
    orchestrator = CRMOrchestrator()
    state = orchestrator.process(query, context)
    
    # LangGraph returns a dict, not CRMState object
    if isinstance(state, dict):
        return {
            "query": state.get("user_query", query),
            "agent": state.get("selected_agent"),
            "operation": state.get("operation_type"),
            "entity": state.get("entity_type"),
            "response": state.get("agent_response"),
            "guardrails": state.get("guardrails_applied", []),
            "validation_passed": state.get("validation_passed"),
            "execution_steps": state.get("execution_steps", []),
        }
    
    return {
        "query": state.user_query,
        "agent": state.selected_agent.value if state.selected_agent else None,
        "operation": state.operation_type.value if state.operation_type else None,
        "entity": state.entity_type.value if state.entity_type else None,
        "response": state.agent_response,
        "guardrails": state.guardrails_applied,
        "validation_passed": state.validation_passed,
        "execution_steps": state.execution_steps,
    }


# =============================================================================
# CLI
# =============================================================================


if __name__ == "__main__":
    import json
    import sys
    
    logging.basicConfig(level=logging.INFO)
    
    if len(sys.argv) > 1:
        query = " ".join(sys.argv[1:])
    else:
        query = "Tell me about Acme Corp"
    
    print(f"\n{'='*60}")
    print(f"Query: {query}")
    print(f"{'='*60}\n")
    
    result = run_crm_agent(query)
    
    print(f"Agent: {result['agent']}")
    print(f"Operation: {result['operation']}")
    print(f"Entity: {result['entity']}")
    print(f"\nResponse:\n{result['response']}")
    print(f"\nGuardrails: {result['guardrails']}")
    print(f"Validation Passed: {result['validation_passed']}")
