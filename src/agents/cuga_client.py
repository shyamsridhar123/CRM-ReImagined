"""
CUGA Client for Real Agent Integration.

Provides HTTP client to communicate with the CUGA agent service.
CUGA runs as a separate service on localhost:7860 and handles
read operations via API/web task execution.
"""

import asyncio
import json
import logging
from dataclasses import dataclass
from enum import Enum
from typing import Any, Optional

import httpx

from ..config import get_config

logger = logging.getLogger(__name__)


class CUGAMode(str, Enum):
    """CUGA reasoning modes for performance/cost tradeoffs."""
    FAST = "fast"          # Simple lookups, minimal planning
    BALANCED = "balanced"  # Default - good balance of speed and accuracy
    ACCURATE = "accurate"  # Deep planning for complex analysis


class CUGATaskType(str, Enum):
    """Task execution modes."""
    API = "api"    # API-only operations (database queries)
    WEB = "web"    # Browser-based operations
    HYBRID = "hybrid"  # Combined API + web


@dataclass
class CUGARequest:
    """Request payload for CUGA agent."""
    task: str
    mode: CUGAMode = CUGAMode.BALANCED
    task_type: CUGATaskType = CUGATaskType.API
    context: Optional[dict] = None
    timeout_seconds: int = 60
    
    def to_dict(self) -> dict:
        return {
            "task": self.task,
            "mode": self.mode.value,
            "task_type": self.task_type.value,
            "context": self.context or {},
            "timeout_seconds": self.timeout_seconds,
        }


@dataclass
class CUGAResponse:
    """Response from CUGA agent."""
    success: bool
    answer: str
    cited_entities: list[dict]
    executed_steps: list[dict]
    variables: dict
    error: Optional[str] = None
    
    @classmethod
    def from_dict(cls, data: dict) -> "CUGAResponse":
        return cls(
            success=data.get("success", False),
            answer=data.get("answer", data.get("final_answer", "")),
            cited_entities=data.get("cited_entities", []),
            executed_steps=data.get("steps", data.get("executed_steps", [])),
            variables=data.get("variables", {}),
            error=data.get("error"),
        )
    
    @classmethod
    def error_response(cls, error_msg: str) -> "CUGAResponse":
        return cls(
            success=False,
            answer="",
            cited_entities=[],
            executed_steps=[],
            variables={},
            error=error_msg,
        )


class CUGAClient:
    """
    HTTP client for CUGA agent service.
    
    CUGA runs as a separate service (default: localhost:7860) and provides
    a generalist agent for read operations, summaries, and analysis.
    
    Usage:
        client = CUGAClient()
        response = await client.execute_task(
            "Show me all opportunities closing this month for Global Finance Corp"
        )
    """
    
    def __init__(
        self,
        endpoint: Optional[str] = None,
        mode: CUGAMode = CUGAMode.BALANCED,
        timeout: int = 60,
    ):
        config = get_config()
        self.endpoint = endpoint or config.cuga_endpoint
        self.mode = mode
        self.timeout = timeout
        self._client: Optional[httpx.AsyncClient] = None
    
    async def _get_client(self) -> httpx.AsyncClient:
        """Get or create async HTTP client."""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.endpoint,
                timeout=httpx.Timeout(self.timeout),
                headers={"Content-Type": "application/json"},
            )
        return self._client
    
    async def close(self) -> None:
        """Close the HTTP client."""
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            self._client = None
    
    async def health_check(self) -> bool:
        """Check if CUGA service is available."""
        try:
            client = await self._get_client()
            response = await client.get("/health")
            return response.status_code == 200
        except Exception as e:
            logger.warning(f"CUGA health check failed: {e}")
            return False
    
    async def execute_task(
        self,
        task: str,
        mode: Optional[CUGAMode] = None,
        task_type: CUGATaskType = CUGATaskType.API,
        context: Optional[dict] = None,
    ) -> CUGAResponse:
        """
        Execute a task using CUGA agent.
        
        Args:
            task: Natural language task description
            mode: Reasoning mode (fast/balanced/accurate)
            task_type: Execution mode (api/web/hybrid)
            context: Additional context (entity hints, filters, etc.)
        
        Returns:
            CUGAResponse with answer, cited entities, and execution details
        """
        request = CUGARequest(
            task=task,
            mode=mode or self.mode,
            task_type=task_type,
            context=context,
            timeout_seconds=self.timeout,
        )
        
        logger.info(f"CUGA: Executing task in {request.mode.value} mode: {task[:50]}...")
        
        try:
            client = await self._get_client()
            
            # CUGA API endpoint for task execution
            response = await client.post(
                "/api/run",
                json=request.to_dict(),
            )
            
            if response.status_code != 200:
                error_msg = f"CUGA returned status {response.status_code}: {response.text}"
                logger.error(error_msg)
                return CUGAResponse.error_response(error_msg)
            
            data = response.json()
            result = CUGAResponse.from_dict(data)
            
            logger.info(
                f"CUGA: Task completed - success={result.success}, "
                f"entities={len(result.cited_entities)}, steps={len(result.executed_steps)}"
            )
            
            return result
            
        except httpx.TimeoutException:
            error_msg = f"CUGA request timed out after {self.timeout}s"
            logger.error(error_msg)
            return CUGAResponse.error_response(error_msg)
        except httpx.RequestError as e:
            error_msg = f"CUGA connection error: {e}"
            logger.error(error_msg)
            return CUGAResponse.error_response(error_msg)
        except Exception as e:
            error_msg = f"CUGA unexpected error: {e}"
            logger.exception(error_msg)
            return CUGAResponse.error_response(error_msg)
    
    async def execute_crm_query(
        self,
        query: str,
        entity_type: Optional[str] = None,
        entity_hints: Optional[list[str]] = None,
    ) -> CUGAResponse:
        """
        Execute a CRM-specific query.
        
        Convenience method that sets up CRM context for the task.
        
        Args:
            query: Natural language CRM query
            entity_type: Expected entity type (account, contact, opportunity, etc.)
            entity_hints: List of entity names/IDs to help resolution
        
        Returns:
            CUGAResponse with grounded answer from CRM data
        """
        context = {
            "domain": "crm",
            "database": "crm_db",
        }
        
        if entity_type:
            context["expected_entity_type"] = entity_type
        
        if entity_hints:
            context["entity_hints"] = entity_hints
        
        # Enhance query with CRM context
        crm_task = f"""You are querying a CRM database with these entities:
- accounts: Customer accounts and organizations
- contacts: Individual contacts associated with accounts
- leads: Unqualified leads before conversion
- opportunities: Sales opportunities in the pipeline
- quotes: Sales quotes for opportunities
- activities: Tasks, calls, meetings, emails
- cases: Customer support tickets
- campaigns: Marketing campaigns

User query: {query}

Return a grounded answer citing specific entity IDs and names."""
        
        return await self.execute_task(
            task=crm_task,
            mode=CUGAMode.BALANCED,
            task_type=CUGATaskType.API,
            context=context,
        )


# Singleton instance
_cuga_client: Optional[CUGAClient] = None


async def get_cuga_client() -> CUGAClient:
    """Get the singleton CUGA client instance."""
    global _cuga_client
    if _cuga_client is None:
        _cuga_client = CUGAClient()
    return _cuga_client
