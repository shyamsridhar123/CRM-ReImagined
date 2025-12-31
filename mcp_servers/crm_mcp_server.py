"""
CRM PostgreSQL MCP Server

Provides MCP tools for interacting with the CRM PostgreSQL database.
Works with CUGA agent via SSE transport.
"""

import asyncio
import os
from typing import Any
import asyncpg
from fastmcp import FastMCP
from pydantic import BaseModel

# Configuration from environment
DB_CONFIG = {
    "host": os.getenv("CRM_DB_HOST", "localhost"),
    "port": int(os.getenv("CRM_DB_PORT", "5432")),
    "database": os.getenv("CRM_DB_NAME", "crm_db"),
    "user": os.getenv("CRM_DB_USER", "dbuser"),
    "password": os.getenv("CRM_DB_PASSWORD", "dbpass123"),
}

MCP_PORT = int(os.getenv("CRM_MCP_PORT", "8010"))

# Create MCP server
mcp = FastMCP("CRM Database")

# Connection pool (initialized on first request)
_pool: asyncpg.Pool | None = None


async def get_pool() -> asyncpg.Pool:
    """Get or create database connection pool."""
    global _pool
    if _pool is None:
        _pool = await asyncpg.create_pool(**DB_CONFIG, min_size=2, max_size=10)
    return _pool


# ============== Read Tools (for CUGA) ==============


@mcp.tool()
async def list_accounts(
    limit: int = 20,
    offset: int = 0,
    industry: str | None = None,
    account_type: str | None = None,
) -> dict:
    """
    List CRM accounts with optional filtering.
    
    Args:
        limit: Maximum number of accounts to return (default 20, max 100)
        offset: Number of records to skip for pagination
        industry: Filter by industry (e.g., 'Technology', 'Finance')
        account_type: Filter by type (e.g., 'Customer', 'Prospect', 'Partner')
    
    Returns:
        Dict with accounts list and pagination info
    """
    pool = await get_pool()
    
    limit = min(limit, 100)
    
    query = """
        SELECT account_id, account_name, industry, account_type, website,
               annual_revenue, employee_count, created_at
        FROM accounts
        WHERE 1=1
    """
    params = []
    param_idx = 1
    
    if industry:
        query += f" AND industry = ${param_idx}"
        params.append(industry)
        param_idx += 1
    
    if account_type:
        query += f" AND account_type = ${param_idx}"
        params.append(account_type)
        param_idx += 1
    
    query += f" ORDER BY account_name LIMIT ${param_idx} OFFSET ${param_idx + 1}"
    params.extend([limit, offset])
    
    async with pool.acquire() as conn:
        rows = await conn.fetch(query, *params)
        count_query = "SELECT COUNT(*) FROM accounts WHERE 1=1"
        if industry:
            count_query += f" AND industry = $1"
        if account_type:
            idx = 2 if industry else 1
            count_query += f" AND account_type = ${idx}"
        count_params = [p for p in [industry, account_type] if p]
        total = await conn.fetchval(count_query, *count_params) if count_params else await conn.fetchval(count_query)
    
    return {
        "accounts": [dict(r) for r in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(rows) < total,
    }


@mcp.tool()
async def get_account(account_id: str) -> dict:
    """
    Get detailed information about a specific account.
    
    Args:
        account_id: The UUID of the account
    
    Returns:
        Account details including contacts and opportunities
    """
    pool = await get_pool()
    
    async with pool.acquire() as conn:
        account = await conn.fetchrow(
            "SELECT * FROM accounts WHERE account_id = $1",
            account_id
        )
        if not account:
            return {"error": f"Account {account_id} not found"}
        
        contacts = await conn.fetch(
            "SELECT contact_id, first_name, last_name, email, title FROM contacts WHERE account_id = $1 LIMIT 10",
            account_id
        )
        
        opportunities = await conn.fetch(
            "SELECT opportunity_id, opportunity_name, stage, amount, close_date FROM opportunities WHERE account_id = $1 LIMIT 10",
            account_id
        )
    
    return {
        "account": dict(account),
        "contacts": [dict(c) for c in contacts],
        "opportunities": [dict(o) for o in opportunities],
    }


@mcp.tool()
async def list_contacts(
    limit: int = 20,
    offset: int = 0,
    account_id: str | None = None,
) -> dict:
    """
    List CRM contacts with optional filtering.
    
    Args:
        limit: Maximum number of contacts to return (default 20, max 100)
        offset: Number of records to skip for pagination
        account_id: Filter by account UUID
    
    Returns:
        Dict with contacts list and pagination info
    """
    pool = await get_pool()
    limit = min(limit, 100)
    
    query = """
        SELECT c.contact_id, c.first_name, c.last_name, c.email, c.title,
               c.phone, a.account_name, c.created_at
        FROM contacts c
        LEFT JOIN accounts a ON c.account_id = a.account_id
        WHERE 1=1
    """
    params = []
    param_idx = 1
    
    if account_id:
        query += f" AND c.account_id = ${param_idx}"
        params.append(account_id)
        param_idx += 1
    
    query += f" ORDER BY c.last_name, c.first_name LIMIT ${param_idx} OFFSET ${param_idx + 1}"
    params.extend([limit, offset])
    
    async with pool.acquire() as conn:
        rows = await conn.fetch(query, *params)
        total = await conn.fetchval("SELECT COUNT(*) FROM contacts")
    
    return {
        "contacts": [dict(r) for r in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@mcp.tool()
async def list_opportunities(
    limit: int = 20,
    offset: int = 0,
    stage: str | None = None,
    account_id: str | None = None,
) -> dict:
    """
    List CRM opportunities with optional filtering.
    
    Args:
        limit: Maximum number of opportunities to return (default 20, max 100)
        offset: Number of records to skip for pagination
        stage: Filter by stage (e.g., 'Prospecting', 'Qualification', 'Proposal', 'Negotiation', 'Closed Won', 'Closed Lost')
        account_id: Filter by account UUID
    
    Returns:
        Dict with opportunities list and pagination info
    """
    pool = await get_pool()
    limit = min(limit, 100)
    
    query = """
        SELECT o.opportunity_id, o.opportunity_name, o.stage, o.amount, 
               o.probability, o.close_date, a.account_name, o.created_at
        FROM opportunities o
        LEFT JOIN accounts a ON o.account_id = a.account_id
        WHERE 1=1
    """
    params = []
    param_idx = 1
    
    if stage:
        query += f" AND o.stage = ${param_idx}"
        params.append(stage)
        param_idx += 1
    
    if account_id:
        query += f" AND o.account_id = ${param_idx}"
        params.append(account_id)
        param_idx += 1
    
    query += f" ORDER BY o.close_date LIMIT ${param_idx} OFFSET ${param_idx + 1}"
    params.extend([limit, offset])
    
    async with pool.acquire() as conn:
        rows = await conn.fetch(query, *params)
        total = await conn.fetchval("SELECT COUNT(*) FROM opportunities")
    
    return {
        "opportunities": [dict(r) for r in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@mcp.tool()
async def list_leads(
    limit: int = 20,
    offset: int = 0,
    status: str | None = None,
) -> dict:
    """
    List CRM leads with optional filtering.
    
    Args:
        limit: Maximum number of leads to return (default 20, max 100)
        offset: Number of records to skip for pagination
        status: Filter by status (e.g., 'New', 'Contacted', 'Qualified', 'Converted', 'Disqualified')
    
    Returns:
        Dict with leads list and pagination info
    """
    pool = await get_pool()
    limit = min(limit, 100)
    
    query = """
        SELECT lead_id, first_name, last_name, email, company, title,
               lead_source, status, created_at
        FROM leads
        WHERE 1=1
    """
    params = []
    param_idx = 1
    
    if status:
        query += f" AND status = ${param_idx}"
        params.append(status)
        param_idx += 1
    
    query += f" ORDER BY created_at DESC LIMIT ${param_idx} OFFSET ${param_idx + 1}"
    params.extend([limit, offset])
    
    async with pool.acquire() as conn:
        rows = await conn.fetch(query, *params)
        total = await conn.fetchval("SELECT COUNT(*) FROM leads")
    
    return {
        "leads": [dict(r) for r in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@mcp.tool()
async def search_crm(
    query: str,
    entity_types: list[str] | None = None,
    limit: int = 20,
) -> dict:
    """
    Search across CRM entities by name, email, or company.
    
    Args:
        query: Search term (searches names, emails, company names)
        entity_types: List of entity types to search ('accounts', 'contacts', 'leads', 'opportunities')
        limit: Maximum results per entity type (default 20)
    
    Returns:
        Dict with search results grouped by entity type
    """
    pool = await get_pool()
    
    if entity_types is None:
        entity_types = ["accounts", "contacts", "leads", "opportunities"]
    
    search_pattern = f"%{query}%"
    results = {}
    
    async with pool.acquire() as conn:
        if "accounts" in entity_types:
            rows = await conn.fetch(
                """SELECT account_id, account_name, industry, account_type 
                   FROM accounts WHERE account_name ILIKE $1 LIMIT $2""",
                search_pattern, limit
            )
            results["accounts"] = [dict(r) for r in rows]
        
        if "contacts" in entity_types:
            rows = await conn.fetch(
                """SELECT contact_id, first_name, last_name, email, title 
                   FROM contacts 
                   WHERE first_name ILIKE $1 OR last_name ILIKE $1 OR email ILIKE $1 
                   LIMIT $2""",
                search_pattern, limit
            )
            results["contacts"] = [dict(r) for r in rows]
        
        if "leads" in entity_types:
            rows = await conn.fetch(
                """SELECT lead_id, first_name, last_name, email, company 
                   FROM leads 
                   WHERE first_name ILIKE $1 OR last_name ILIKE $1 OR company ILIKE $1 
                   LIMIT $2""",
                search_pattern, limit
            )
            results["leads"] = [dict(r) for r in rows]
        
        if "opportunities" in entity_types:
            rows = await conn.fetch(
                """SELECT opportunity_id, opportunity_name, stage, amount 
                   FROM opportunities WHERE opportunity_name ILIKE $1 LIMIT $2""",
                search_pattern, limit
            )
            results["opportunities"] = [dict(r) for r in rows]
    
    return {
        "query": query,
        "results": results,
        "total_results": sum(len(v) for v in results.values()),
    }


@mcp.tool()
async def get_pipeline_summary() -> dict:
    """
    Get a summary of the sales pipeline.
    
    Returns:
        Pipeline summary with opportunity counts and values by stage
    """
    pool = await get_pool()
    
    async with pool.acquire() as conn:
        stages = await conn.fetch("""
            SELECT stage, COUNT(*) as count, COALESCE(SUM(amount), 0) as total_value,
                   COALESCE(AVG(probability), 0) as avg_probability
            FROM opportunities
            GROUP BY stage
            ORDER BY 
                CASE stage 
                    WHEN 'Prospecting' THEN 1
                    WHEN 'Qualification' THEN 2
                    WHEN 'Needs Analysis' THEN 3
                    WHEN 'Proposal' THEN 4
                    WHEN 'Negotiation' THEN 5
                    WHEN 'Closed Won' THEN 6
                    WHEN 'Closed Lost' THEN 7
                    ELSE 8
                END
        """)
        
        total_pipeline = await conn.fetchrow("""
            SELECT COUNT(*) as total_opportunities,
                   COALESCE(SUM(amount), 0) as total_value,
                   COALESCE(SUM(amount * probability / 100), 0) as weighted_value
            FROM opportunities
            WHERE stage NOT IN ('Closed Won', 'Closed Lost')
        """)
    
    return {
        "stages": [dict(s) for s in stages],
        "total_open_opportunities": total_pipeline["total_opportunities"],
        "total_pipeline_value": float(total_pipeline["total_value"]),
        "weighted_pipeline_value": float(total_pipeline["weighted_value"]),
    }


# ============== Write Tools (require confirmation) ==============


@mcp.tool()
async def create_contact(
    first_name: str,
    last_name: str,
    email: str,
    account_id: str,
    title: str | None = None,
    phone: str | None = None,
    dry_run: bool = True,
) -> dict:
    """
    Create a new contact in the CRM.
    
    Args:
        first_name: Contact's first name
        last_name: Contact's last name
        email: Contact's email address
        account_id: UUID of the associated account
        title: Job title (optional)
        phone: Phone number (optional)
        dry_run: If True, only validate and preview (default True)
    
    Returns:
        Preview of changes (dry_run=True) or created contact (dry_run=False)
    """
    pool = await get_pool()
    
    # Validate account exists
    async with pool.acquire() as conn:
        account = await conn.fetchrow(
            "SELECT account_id, account_name FROM accounts WHERE account_id = $1",
            account_id
        )
        if not account:
            return {"error": f"Account {account_id} not found", "success": False}
        
        # Check email uniqueness
        existing = await conn.fetchrow(
            "SELECT contact_id FROM contacts WHERE email = $1",
            email
        )
        if existing:
            return {"error": f"Contact with email {email} already exists", "success": False}
    
    if dry_run:
        return {
            "success": True,
            "dry_run": True,
            "preview": {
                "action": "create_contact",
                "data": {
                    "first_name": first_name,
                    "last_name": last_name,
                    "email": email,
                    "account_name": account["account_name"],
                    "title": title,
                    "phone": phone,
                },
            },
            "message": "Set dry_run=False to execute this change",
        }
    
    # Execute create
    async with pool.acquire() as conn:
        import uuid
        contact_id = str(uuid.uuid4())
        await conn.execute("""
            INSERT INTO contacts (contact_id, first_name, last_name, email, account_id, title, phone)
            VALUES ($1, $2, $3, $4, $5, $6, $7)
        """, contact_id, first_name, last_name, email, account_id, title, phone)
    
    return {
        "success": True,
        "contact_id": contact_id,
        "message": f"Created contact {first_name} {last_name}",
    }


@mcp.tool()
async def update_opportunity_stage(
    opportunity_id: str,
    new_stage: str,
    next_step: str | None = None,
    dry_run: bool = True,
) -> dict:
    """
    Update an opportunity's stage in the sales pipeline.
    
    Args:
        opportunity_id: UUID of the opportunity
        new_stage: New stage value (Prospecting, Qualification, Needs Analysis, Proposal, Negotiation, Closed Won, Closed Lost)
        next_step: Optional next step description
        dry_run: If True, only validate and preview (default True)
    
    Returns:
        Preview of changes (dry_run=True) or updated opportunity (dry_run=False)
    """
    pool = await get_pool()
    
    valid_stages = ["Prospecting", "Qualification", "Needs Analysis", "Proposal", "Negotiation", "Closed Won", "Closed Lost"]
    if new_stage not in valid_stages:
        return {"error": f"Invalid stage. Must be one of: {valid_stages}", "success": False}
    
    async with pool.acquire() as conn:
        opp = await conn.fetchrow(
            "SELECT opportunity_id, opportunity_name, stage, amount FROM opportunities WHERE opportunity_id = $1",
            opportunity_id
        )
        if not opp:
            return {"error": f"Opportunity {opportunity_id} not found", "success": False}
    
    if dry_run:
        return {
            "success": True,
            "dry_run": True,
            "preview": {
                "action": "update_opportunity_stage",
                "opportunity_name": opp["opportunity_name"],
                "current_stage": opp["stage"],
                "new_stage": new_stage,
                "next_step": next_step,
            },
            "message": "Set dry_run=False to execute this change",
        }
    
    # Execute update
    async with pool.acquire() as conn:
        if next_step:
            await conn.execute(
                "UPDATE opportunities SET stage = $1, next_step = $2, updated_at = NOW() WHERE opportunity_id = $3",
                new_stage, next_step, opportunity_id
            )
        else:
            await conn.execute(
                "UPDATE opportunities SET stage = $1, updated_at = NOW() WHERE opportunity_id = $2",
                new_stage, opportunity_id
            )
    
    return {
        "success": True,
        "opportunity_id": opportunity_id,
        "message": f"Updated {opp['opportunity_name']} stage from {opp['stage']} to {new_stage}",
    }


@mcp.tool()
async def convert_lead(
    lead_id: str,
    create_opportunity: bool = True,
    opportunity_name: str | None = None,
    opportunity_amount: float | None = None,
    dry_run: bool = True,
) -> dict:
    """
    Convert a qualified lead to an account, contact, and optionally an opportunity.
    
    Args:
        lead_id: UUID of the lead to convert
        create_opportunity: Whether to create an opportunity (default True)
        opportunity_name: Name for the opportunity (defaults to lead company name)
        opportunity_amount: Initial opportunity amount
        dry_run: If True, only validate and preview (default True)
    
    Returns:
        Preview of changes (dry_run=True) or conversion result (dry_run=False)
    """
    pool = await get_pool()
    
    async with pool.acquire() as conn:
        lead = await conn.fetchrow(
            "SELECT * FROM leads WHERE lead_id = $1",
            lead_id
        )
        if not lead:
            return {"error": f"Lead {lead_id} not found", "success": False}
        
        if lead["status"] not in ["Qualified", "Contacted"]:
            return {
                "error": f"Lead must be Qualified or Contacted to convert. Current status: {lead['status']}",
                "success": False
            }
    
    opp_name = opportunity_name or f"{lead['company']} - New Opportunity"
    
    if dry_run:
        return {
            "success": True,
            "dry_run": True,
            "preview": {
                "action": "convert_lead",
                "lead_name": f"{lead['first_name']} {lead['last_name']}",
                "will_create": {
                    "account": {"name": lead["company"]},
                    "contact": {
                        "name": f"{lead['first_name']} {lead['last_name']}",
                        "email": lead["email"],
                    },
                    "opportunity": {
                        "name": opp_name,
                        "amount": opportunity_amount,
                    } if create_opportunity else None,
                },
                "lead_status_after": "Converted",
            },
            "message": "Set dry_run=False to execute this conversion",
        }
    
    # Execute conversion
    import uuid
    
    async with pool.acquire() as conn:
        async with conn.transaction():
            # Create account
            account_id = str(uuid.uuid4())
            await conn.execute("""
                INSERT INTO accounts (account_id, account_name, industry, account_type)
                VALUES ($1, $2, $3, 'Customer')
            """, account_id, lead["company"], lead.get("industry"))
            
            # Create contact
            contact_id = str(uuid.uuid4())
            await conn.execute("""
                INSERT INTO contacts (contact_id, first_name, last_name, email, title, phone, account_id)
                VALUES ($1, $2, $3, $4, $5, $6, $7)
            """, contact_id, lead["first_name"], lead["last_name"], lead["email"], lead.get("title"), lead.get("phone"), account_id)
            
            opportunity_id = None
            if create_opportunity:
                opportunity_id = str(uuid.uuid4())
                await conn.execute("""
                    INSERT INTO opportunities (opportunity_id, opportunity_name, account_id, stage, amount, primary_contact_id)
                    VALUES ($1, $2, $3, 'Prospecting', $4, $5)
                """, opportunity_id, opp_name, account_id, opportunity_amount or 0, contact_id)
            
            # Update lead status
            await conn.execute("""
                UPDATE leads SET status = 'Converted', 
                    converted_account_id = $1, converted_contact_id = $2, converted_opportunity_id = $3,
                    updated_at = NOW()
                WHERE lead_id = $4
            """, account_id, contact_id, opportunity_id, lead_id)
    
    return {
        "success": True,
        "message": f"Converted lead {lead['first_name']} {lead['last_name']}",
        "created": {
            "account_id": account_id,
            "contact_id": contact_id,
            "opportunity_id": opportunity_id,
        },
    }


def main():
    """Run the CRM MCP server."""
    print(f"Starting CRM MCP Server on port {MCP_PORT}...")
    print(f"Database: {DB_CONFIG['host']}:{DB_CONFIG['port']}/{DB_CONFIG['database']}")
    mcp.run(transport="sse", port=MCP_PORT)


if __name__ == "__main__":
    main()
