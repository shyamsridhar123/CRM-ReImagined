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


async def get_sample_account():
    """Get a sample account from the database dynamically."""
    db = await get_db_tools()
    accounts = await db.fetch_entities(
        entity_type="accounts",
        limit=1,
        order_by="created_at",
    )
    return accounts.rows[0] if accounts.rows else None


async def get_sample_opportunity():
    """Get a sample opportunity from the database dynamically."""
    db = await get_db_tools()
    opportunities = await db.fetch_entities(
        entity_type="opportunities",
        limit=1,
        order_by="created_at",
    )
    return opportunities.rows[0] if opportunities.rows else None


async def demo_cuga_read_operation():
    """
    Demo: CUGA agent handling a read query.
    
    Dynamically fetches a sample account and queries its opportunities.
    """
    # Get a sample account first
    sample_account = await get_sample_account()
    if not sample_account:
        logger.warning("No accounts found in database for demo")
        return None
    
    account_name = sample_account.get("account_name", "Unknown")
    account_id = sample_account.get("account_id")
    
    with trace_crm_operation(
        operation_name="fetch_account_opportunities",
        agent="cuga",
        entity_type="opportunities",
        action="read",
        attributes={"crm.reasoning_mode": "fast"},
    ) as span:
        db = await get_db_tools()
        
        span.set_attribute("crm.account_found", True)
        span.set_attribute("crm.entity_id", str(account_id))
        span.set_attribute("crm.account_name", account_name)
        
        # Get related opportunities
        try:
            opportunities = await db.get_related_entities(
                entity_type="accounts",
                entity_id=account_id,
                relationship="opportunities",
            )
            
            span.set_attribute("crm.result_count", opportunities.row_count)
            
            logger.info(
                f"CUGA: Found {opportunities.row_count} opportunities for {account_name}",
                extra={"redacted": redact_for_logging(opportunities.rows[:3])},  # Limit for logging
            )
            
            return opportunities
        except ValueError as e:
            logger.info(f"No opportunities relationship defined for accounts: {e}")
            # Fallback: direct query
            opportunities = await db.fetch_entities(
                entity_type="opportunities",
                filters={"account_id": str(account_id)},
                limit=10,
            )
            span.set_attribute("crm.result_count", opportunities.row_count)
            logger.info(f"CUGA: Found {opportunities.row_count} opportunities via direct query")
            return opportunities


async def demo_lightning_write_operation():
    """
    Demo: Lightning agent handling a write operation.
    
    Dynamically fetches a sample opportunity and previews an update.
    """
    sample_opp = await get_sample_opportunity()
    if not sample_opp:
        logger.warning("No opportunities found in database for demo")
        return None
    
    opp_id = str(sample_opp.get("opportunity_id"))
    opp_name = sample_opp.get("opportunity_name", "Unknown")
    current_stage = sample_opp.get("stage", "Unknown")
    
    with trace_crm_operation(
        operation_name="update_opportunity_stage",
        agent="lightning",
        entity_type="opportunity",
        entity_id=opp_id,
        action="update",
        attributes={"crm.dry_run": True},
    ) as span:
        db = await get_db_tools()
        
        # Determine next stage (just for demo - cycle through stages)
        next_stage = "Proposal" if current_stage != "Proposal" else "Negotiation"
        
        logger.info(f"Lightning DRY-RUN: Previewing update for '{opp_name}'")
        logger.info(f"  Current stage: {current_stage}")
        logger.info(f"  Proposed stage: {next_stage}")
        
        # Dry-run update (preview mode)
        result = await db.update_entity(
            entity_type="opportunities",
            entity_id=opp_id,
            changes={
                "stage": next_stage,
                "next_step": "Follow up in 3 days",
            },
            dry_run=True,  # Always start with dry-run
        )
        
        span.set_attribute("crm.dry_run_success", result.success)
        span.set_attribute("crm.transaction_id", result.transaction_id)
        span.set_attribute("crm.opportunity_name", opp_name)
        
        if result.success:
            logger.info(
                f"Lightning DRY-RUN: Preview successful",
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
