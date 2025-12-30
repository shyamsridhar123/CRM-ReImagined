#!/usr/bin/env python3
"""
Agentic CRM - Main Entrypoint

Demonstrates:
1. OpenTelemetry tracing initialization
2. Two-agent routing (CUGA for reads, Lightning for writes)
3. Database operations with automatic span instrumentation
"""

import asyncio
import logging
from typing import Optional

from src import setup_tracing, get_config
from src.observability.tracing import trace_crm_operation
from src.observability.spans import AgentType, CRMAction
from src.tools.database import get_db_tools
from src.tools.redaction import redact_for_logging

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


async def demo_cuga_read_operation():
    """
    Demo: CUGA agent handling a read query.
    
    Example user intent: "Show me all opportunities for Contoso"
    """
    with trace_crm_operation(
        operation_name="fetch_account_opportunities",
        agent="cuga",
        entity_type="opportunities",
        action="read",
        attributes={"crm.reasoning_mode": "fast"},
    ) as span:
        db = await get_db_tools()
        
        # First, find the account
        accounts = await db.fetch_entities(
            entity_type="accounts",
            filters={"name": "Contoso"},
            limit=1,
        )
        
        if accounts.row_count == 0:
            span.set_attribute("crm.account_found", False)
            logger.info("Account 'Contoso' not found")
            return None
        
        account = accounts.rows[0]
        account_id = account.get("account_id")
        span.set_attribute("crm.account_found", True)
        span.set_attribute("crm.entity_id", str(account_id))
        
        # Get related opportunities
        opportunities = await db.get_related_entities(
            entity_type="accounts",
            entity_id=account_id,
            relationship="opportunities",
        )
        
        span.set_attribute("crm.result_count", opportunities.row_count)
        
        logger.info(
            f"CUGA: Found {opportunities.row_count} opportunities for Contoso",
            extra={"redacted": redact_for_logging(opportunities.rows)},
        )
        
        return opportunities


async def demo_lightning_write_operation():
    """
    Demo: Lightning agent handling a write operation.
    
    Example user intent: "Update the opportunity stage to 'Proposal Sent'"
    """
    with trace_crm_operation(
        operation_name="update_opportunity_stage",
        agent="lightning",
        entity_type="opportunity",
        entity_id="opp-demo-123",
        action="update",
        attributes={"crm.dry_run": True},
    ) as span:
        db = await get_db_tools()
        
        # Dry-run update (preview mode)
        result = await db.update_entity(
            entity_type="opportunities",
            entity_id="opp-demo-123",
            changes={
                "stage": "Proposal Sent",
                "next_action": "Follow up in 3 days",
            },
            dry_run=True,  # Always start with dry-run
        )
        
        span.set_attribute("crm.dry_run_success", result.success)
        span.set_attribute("crm.transaction_id", result.transaction_id)
        
        if result.success:
            logger.info(
                f"Lightning DRY-RUN: Would update opportunity",
                extra={
                    "changes_preview": result.changes_applied,
                    "transaction_id": result.transaction_id,
                },
            )
        else:
            span.set_attribute("crm.error", result.error_message)
            logger.warning(f"Lightning: Update preview failed - {result.error_message}")
        
        return result


async def main():
    """Main entry point demonstrating tracing integration."""
    config = get_config()
    
    # Initialize tracing (connects to AI Toolkit trace viewer)
    tracer = setup_tracing(
        service_name=config.tracing.service_name,
        otlp_endpoint=config.tracing.otlp_endpoint,
        enable_sensitive_data=config.tracing.enable_sensitive_data,
    )
    
    logger.info("=" * 60)
    logger.info("Agentic CRM System - Tracing Demo")
    logger.info(f"OTLP Endpoint: {config.tracing.otlp_endpoint}")
    logger.info(f"Service Name: {config.tracing.service_name}")
    logger.info("=" * 60)
    
    # Demo read operation (CUGA)
    logger.info("\n[DEMO 1] CUGA Read Operation")
    try:
        await demo_cuga_read_operation()
    except Exception as e:
        logger.error(f"CUGA demo failed: {e}")
    
    # Demo write operation (Lightning)
    logger.info("\n[DEMO 2] Lightning Write Operation (Dry-Run)")
    try:
        await demo_lightning_write_operation()
    except Exception as e:
        logger.error(f"Lightning demo failed: {e}")
    
    logger.info("\n" + "=" * 60)
    logger.info("Demo complete. Check AI Toolkit Trace Viewer for spans.")
    logger.info("Run: AI Toolkit > Open Trace Viewer (Ctrl+Shift+P)")
    logger.info("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
