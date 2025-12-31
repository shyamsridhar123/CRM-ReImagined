"""
Shared utility functions for the Agentic CRM system.
"""

import asyncio
import re
from typing import Any, Callable, TypeVar, Coroutine

T = TypeVar("T")


# =============================================================================
# Entity Name Utilities
# =============================================================================

# Irregular plural forms
IRREGULAR_PLURALS = {
    "opportunity": "opportunities",
    "activity": "activities",
    "company": "companies",
    "category": "categories",
    "entity": "entities",
    "policy": "policies",
}

IRREGULAR_SINGULARS = {v: k for k, v in IRREGULAR_PLURALS.items()}


def pluralize_entity(entity: str) -> str:
    """
    Convert singular entity name to plural table name.
    
    Examples:
        account -> accounts
        opportunity -> opportunities
        activity -> activities
    """
    if not entity:
        return entity
    
    entity_lower = entity.lower()
    
    # Check irregular plurals
    if entity_lower in IRREGULAR_PLURALS:
        return IRREGULAR_PLURALS[entity_lower]
    
    # Already plural
    if entity_lower.endswith("s"):
        return entity_lower
    
    # Standard pluralization
    return entity_lower + "s"


def singularize_entity(entity: str) -> str:
    """
    Convert plural table name to singular entity name.
    
    Examples:
        accounts -> account
        opportunities -> opportunity
        activities -> activity
    """
    if not entity:
        return entity
    
    entity_lower = entity.lower()
    
    # Check irregular singulars
    if entity_lower in IRREGULAR_SINGULARS:
        return IRREGULAR_SINGULARS[entity_lower]
    
    # Already singular
    if not entity_lower.endswith("s"):
        return entity_lower
    
    # Standard singularization
    return entity_lower.rstrip("s")


def get_id_column(entity_type: str) -> str:
    """
    Get the primary key column name for an entity type.
    Works with both singular and plural forms.
    
    Examples:
        accounts -> account_id
        opportunity -> opportunity_id
        quote_line_items -> line_item_id
    """
    # Known ID column mappings (use singular form as key)
    id_columns = {
        "user": "user_id",
        "account": "account_id",
        "contact": "contact_id",
        "lead": "lead_id",
        "opportunity": "opportunity_id",
        "activity": "activity_id",
        "touchpoint": "touchpoint_id",
        "case": "case_id",
        "campaign": "campaign_id",
        "product": "product_id",
        "quote": "quote_id",
        "quote_line_item": "line_item_id",
        "team": "team_id",
        "note": "note_id",
        "attachment": "attachment_id",
    }
    
    # Normalize to singular
    singular = singularize_entity(entity_type)
    
    # Handle special case for quote_line_items
    if entity_type == "quote_line_items":
        return "line_item_id"
    
    return id_columns.get(singular, f"{singular}_id")


def get_name_column(entity_type: str) -> str:
    """
    Get the display name column for an entity type.
    
    Examples:
        accounts -> account_name
        contacts -> last_name
        opportunities -> opportunity_name
    """
    name_columns = {
        "accounts": "account_name",
        "contacts": "last_name",
        "opportunities": "opportunity_name",
        "leads": "company_name",
        "quotes": "quote_name",
        "activities": "subject",
        "cases": "subject",
        "campaigns": "campaign_name",
        "products": "product_name",
        "users": "username",
    }
    
    # Normalize to plural
    plural = pluralize_entity(entity_type)
    return name_columns.get(plural, "name")


# =============================================================================
# Async Utilities
# =============================================================================


def run_sync(coro: Coroutine[Any, Any, T]) -> T:
    """
    Run an async coroutine synchronously.
    
    Handles the case where there may or may not be an existing event loop.
    This is the preferred way to call async code from sync contexts.
    """
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        # No running loop - create new one
        return asyncio.run(coro)
    
    if loop.is_running():
        # Loop is running - use nest_asyncio or create new loop in thread
        import concurrent.futures
        import threading
        
        result = None
        exception = None
        
        def run_in_thread():
            nonlocal result, exception
            try:
                result = asyncio.run(coro)
            except Exception as e:
                exception = e
        
        thread = threading.Thread(target=run_in_thread)
        thread.start()
        thread.join()
        
        if exception:
            raise exception
        return result
    else:
        return loop.run_until_complete(coro)


# =============================================================================
# String Utilities
# =============================================================================


def extract_uuid(text: str) -> str | None:
    """
    Extract a UUID from text.
    
    Returns the first UUID found, or None if no UUID is present.
    """
    uuid_pattern = r'[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}'
    match = re.search(uuid_pattern, text)
    return match.group(0) if match else None


def sanitize_identifier(name: str) -> str:
    """
    Sanitize a string to be a valid SQL identifier.
    
    Only allows alphanumeric characters and underscores.
    Raises ValueError if the name is invalid.
    """
    if not name:
        raise ValueError("Identifier cannot be empty")
    
    pattern = re.compile(r'^[a-zA-Z_][a-zA-Z0-9_]*$')
    if not pattern.match(name):
        raise ValueError(f"Invalid identifier: {name}")
    
    return name
