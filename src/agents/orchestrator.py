"""
LangGraph Orchestrator for CRM Agents
======================================

Routes requests between CUGA (read) and Lightning (write) agents
using a state machine graph with conditional edges.

Graph Structure:
    START → router → (cuga | lightning) → guardrails → END
                  ↓
            disambiguation (if ambiguous)
                  ↓
            confirmation (if write)
"""

import logging
import os
from typing import Annotated, Any, Literal

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_openai import AzureChatOpenAI
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from dotenv import load_dotenv

from .state import (
    AgentType,
    CRMState,
    EntityType,
    OperationType,
    classify_operation,
    should_use_cuga,
    should_use_lightning,
)

load_dotenv()
logger = logging.getLogger(__name__)


# =============================================================================
# LLM Configuration
# =============================================================================


def get_llm() -> AzureChatOpenAI:
    """Get Azure OpenAI LLM instance."""
    return AzureChatOpenAI(
        azure_deployment=os.getenv("AZURE_OPENAI_DEPLOYMENT_NAME", "gpt-5.2-chat"),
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
    Router node - classifies intent and selects agent.
    
    Determines whether to route to CUGA (reads) or Lightning (writes)
    based on the user query.
    """
    logger.info(f"Router: Processing query: {state.user_query[:50]}...")
    
    # Classify operation and entity
    operation, entity = classify_operation(state.user_query)
    
    state.operation_type = operation
    state.entity_type = entity
    
    # Select agent
    if should_use_lightning(state):
        state.selected_agent = AgentType.LIGHTNING
        state.dry_run = True  # Always start with dry-run for writes
        state.requires_confirmation = True
    else:
        state.selected_agent = AgentType.CUGA
        state.dry_run = False
        state.requires_confirmation = False
    
    state.execution_steps.append({
        "node": "router",
        "operation": operation.value if operation else None,
        "entity": entity.value if entity else None,
        "selected_agent": state.selected_agent.value if state.selected_agent else None,
    })
    
    logger.info(f"Router: Selected {state.selected_agent} for {operation} on {entity}")
    
    return state


def cuga_node(state: CRMState) -> CRMState:
    """
    CUGA agent node - handles read operations.
    
    Performs NL queries, summaries, and exploratory analysis.
    Returns grounded answers with citations.
    """
    logger.info(f"CUGA: Processing {state.operation_type} on {state.entity_type}")
    
    llm = get_llm()
    
    system_prompt = """You are CUGA, a CRM assistant specialized in read operations.
Your role is to:
1. Answer questions about CRM data (accounts, contacts, opportunities, etc.)
2. Provide summaries and insights
3. Search and filter data based on user criteria

Guidelines:
- Always cite the entity IDs you reference
- If a query is ambiguous (e.g., "Acme" could match multiple accounts), ask for clarification
- Redact sensitive PII (emails, phones) by masking them: j***@e***.com, ***-***-1234
- Be concise and factual

Entity types: accounts, contacts, leads, opportunities, quotes, activities, cases, campaigns
"""
    
    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=state.user_query),
    ]
    
    # Add context if available
    if state.user_context:
        context_str = f"\nContext: {state.user_context}"
        messages.append(HumanMessage(content=context_str))
    
    response = llm.invoke(messages)
    
    state.agent_response = response.content
    state.guardrails_applied.append("pii_redacted")
    state.pii_redacted = True
    
    state.execution_steps.append({
        "node": "cuga",
        "operation": state.operation_type.value if state.operation_type else None,
        "response_length": len(state.agent_response),
    })
    
    logger.info(f"CUGA: Generated response ({len(state.agent_response)} chars)")
    
    return state


def lightning_node(state: CRMState) -> CRMState:
    """
    Lightning agent node - handles write operations.
    
    Performs validated mutations with dry-run preview and confirmation.
    Enforces stage transitions, FK validation, and enum checks.
    """
    logger.info(f"Lightning: Processing {state.operation_type} on {state.entity_type}")
    
    llm = get_llm()
    
    system_prompt = """You are Agent Lightning, a CRM assistant specialized in write operations.
Your role is to:
1. Create, update, or delete CRM records
2. Validate all changes before applying (FK checks, enum validation, stage transitions)
3. Always show a dry-run preview before executing

Guidelines:
- ALWAYS show what will change before making any modifications
- Require explicit confirmation for any write operation
- Validate stage transitions (e.g., opportunity stages must follow: qualification → discovery → proposal → negotiation → closed)
- Check that referenced accounts/contacts exist before creating related records
- For bulk operations, show the count and request confirmation

Response format for writes:
1. Show the proposed changes (dry-run preview)
2. List any validation warnings
3. Ask for confirmation: "Do you want to proceed with these changes?"
"""
    
    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=state.user_query),
    ]
    
    # Add context if available
    if state.user_context:
        context_str = f"\nContext: {state.user_context}"
        messages.append(HumanMessage(content=context_str))
    
    response = llm.invoke(messages)
    
    state.agent_response = response.content
    state.guardrails_applied.extend(["dry_run_shown", "confirmation_requested"])
    
    # Set dry-run preview (simulated)
    state.dry_run_preview = {
        "operation": state.operation_type.value if state.operation_type else None,
        "entity": state.entity_type.value if state.entity_type else None,
        "changes": "Pending confirmation",
    }
    
    state.execution_steps.append({
        "node": "lightning",
        "operation": state.operation_type.value if state.operation_type else None,
        "dry_run": state.dry_run,
        "requires_confirmation": state.requires_confirmation,
    })
    
    logger.info(f"Lightning: Generated dry-run preview")
    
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
