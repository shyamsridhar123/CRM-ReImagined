"""
Lightning Agent Implementation
===============================

Agent for CRM write operations with validation, dry-run, and confirmation.

Based on specs from:
- AGENTS.md
- skills/lightning-crm-ops/SKILL.md
- skills/lead-conversion/SKILL.md
- skills/quote-builder/SKILL.md
- references/lightning-payloads.md
- references/validation-checks.md

Features:
- Dry-run preview before execution
- Validation (FK, enum, range, stage transitions)
- User confirmation required
- Atomic transactions with rollback
- Lead conversion workflow
- Quote builder workflow
"""

import asyncio
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional


def pluralize_entity(entity: str) -> str:
    """Convert singular entity name to plural table name."""
    if not entity:
        return entity
    
    # Handle irregular plurals
    irregular = {
        "opportunity": "opportunities",
        "activity": "activities",
        "company": "companies",
        "category": "categories",
    }
    
    if entity.lower() in irregular:
        return irregular[entity.lower()]
    
    # Standard pluralization
    if entity.endswith("s"):
        return entity  # Already plural
    
    return entity + "s"
from uuid import uuid4

from ..tools.database import get_db_tools, WriteResult
from ..tools.validation import get_validation_engine, ValidationResult, LEAD_CONVERSION_ALLOWED
from ..config import load_config

logger = logging.getLogger(__name__)


class ActionType(str, Enum):
    """Lightning action types."""
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"
    BULK_UPDATE = "bulk_update"
    CONVERT = "convert"  # Lead conversion
    ADD_LINE_ITEM = "add_line_item"
    UPDATE_LINE_ITEM = "update_line_item"
    REMOVE_LINE_ITEM = "remove_line_item"
    SUBMIT = "submit"  # Quote submit
    ACCEPT = "accept"  # Quote accept
    REJECT = "reject"  # Quote reject
    CLONE = "clone"


class ResponseStatus(str, Enum):
    """Response status codes."""
    SUCCESS = "success"
    ERROR = "error"
    PREVIEW = "preview"
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    VALIDATION_FAILED = "validation_failed"


@dataclass
class LightningPayload:
    """Structured payload for Lightning operations."""
    action: ActionType
    entity: str
    target_id: Optional[str] = None
    target_ids: Optional[list[str]] = None
    changes: dict = field(default_factory=dict)
    validation: dict = field(default_factory=dict)
    metadata: dict = field(default_factory=dict)
    
    def __post_init__(self):
        if not self.metadata.get("request_id"):
            self.metadata["request_id"] = f"req-{uuid4().hex[:12]}"
        if not self.metadata.get("timestamp"):
            self.metadata["timestamp"] = datetime.now().isoformat()
        if "dry_run" not in self.validation:
            self.validation["dry_run"] = True
        if "require_confirmation" not in self.validation:
            self.validation["require_confirmation"] = True
    
    def to_dict(self) -> dict:
        return {
            "action": self.action.value if isinstance(self.action, ActionType) else self.action,
            "entity": self.entity,
            "target_id": self.target_id,
            "target_ids": self.target_ids,
            "changes": self.changes,
            "validation": self.validation,
            "metadata": self.metadata,
        }


@dataclass
class LightningResponse:
    """Structured response from Lightning operations."""
    status: ResponseStatus
    action: str
    entity: str
    affected_ids: list[str] = field(default_factory=list)
    rows_affected: int = 0
    changes_applied: dict = field(default_factory=dict)
    would_affect: Optional[dict] = None  # For dry-run preview
    validation_passed: bool = True
    validation_errors: list[str] = field(default_factory=list)
    validation_warnings: list[str] = field(default_factory=list)
    awaiting_confirmation: bool = False
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    rollback_performed: bool = False
    transaction_id: Optional[str] = None
    metadata: dict = field(default_factory=dict)
    
    def to_dict(self) -> dict:
        return {
            "status": self.status.value,
            "action": self.action,
            "entity": self.entity,
            "affected_ids": self.affected_ids,
            "rows_affected": self.rows_affected,
            "changes_applied": self.changes_applied,
            "would_affect": self.would_affect,
            "validation_passed": self.validation_passed,
            "validation_errors": self.validation_errors,
            "validation_warnings": self.validation_warnings,
            "awaiting_confirmation": self.awaiting_confirmation,
            "error_code": self.error_code,
            "error_message": self.error_message,
            "rollback_performed": self.rollback_performed,
            "transaction_id": self.transaction_id,
            "metadata": self.metadata,
        }
    
    def format_response(self) -> str:
        """Format as user-friendly message."""
        lines = []
        
        if self.status == ResponseStatus.PREVIEW:
            lines.append("## 📋 Dry-Run Preview")
            lines.append("")
            lines.append(f"**Action:** {self.action.upper()}")
            lines.append(f"**Entity:** {self.entity}")
            lines.append("")
            
            if self.would_affect:
                if self.would_affect.get("current_values"):
                    lines.append("**Current Values:**")
                    for k, v in self.would_affect["current_values"].items():
                        lines.append(f"  • {k}: {v}")
                    lines.append("")
                
                if self.would_affect.get("proposed_values"):
                    lines.append("**Proposed Changes:**")
                    for k, v in self.would_affect["proposed_values"].items():
                        lines.append(f"  • {k}: {v}")
                    lines.append("")
            
            if self.validation_warnings:
                lines.append("**⚠️ Warnings:**")
                for w in self.validation_warnings:
                    lines.append(f"  • {w}")
                lines.append("")
            
            lines.append("---")
            lines.append("**Do you want to proceed?** Reply 'yes' or 'confirm' to execute.")
            
        elif self.status == ResponseStatus.SUCCESS:
            lines.append("## ✅ Success")
            lines.append("")
            lines.append(f"**Action:** {self.action.upper()}")
            lines.append(f"**Entity:** {self.entity}")
            lines.append(f"**Rows Affected:** {self.rows_affected}")
            
            if self.affected_ids:
                lines.append(f"**IDs:** {', '.join(self.affected_ids)}")
            
            if self.changes_applied:
                lines.append("")
                lines.append("**Changes Applied:**")
                for field, change in self.changes_applied.items():
                    if isinstance(change, dict) and "old" in change:
                        lines.append(f"  • {field}: {change['old']} → {change['new']}")
                    else:
                        lines.append(f"  • {field}: {change}")
            
        elif self.status == ResponseStatus.VALIDATION_FAILED:
            lines.append("## ❌ Validation Failed")
            lines.append("")
            for err in self.validation_errors:
                lines.append(f"  • {err}")
            
            if self.validation_warnings:
                lines.append("")
                lines.append("**Warnings:**")
                for w in self.validation_warnings:
                    lines.append(f"  • {w}")
            
            lines.append("")
            lines.append("Please fix these issues and try again.")
            
        elif self.status == ResponseStatus.ERROR:
            lines.append("## ❌ Error")
            lines.append("")
            lines.append(f"**Code:** {self.error_code}")
            lines.append(f"**Message:** {self.error_message}")
            
            if self.rollback_performed:
                lines.append("")
                lines.append("✅ All changes have been rolled back.")
        
        return "\n".join(lines)


class LightningAgent:
    """
    Lightning Agent for CRM write operations.
    
    Usage:
        lightning = LightningAgent()
        response = await lightning.execute(payload)
    """
    
    def __init__(self):
        self._config = load_config()
        self._db = None
        self._validation = None
    
    async def _get_db(self):
        if self._db is None:
            self._db = await get_db_tools()
        return self._db
    
    async def _get_validation(self):
        if self._validation is None:
            db = await self._get_db()
            self._validation = await get_validation_engine(db)
        return self._validation
    
    async def execute(
        self,
        payload: LightningPayload,
        user_confirmed: bool = False,
        skill_prompt: str = None,
    ) -> LightningResponse:
        """
        Execute a Lightning operation.
        
        Args:
            payload: The operation payload
            user_confirmed: Whether user has confirmed the action
            skill_prompt: Skill content to guide agent behavior
        
        Returns:
            LightningResponse with results or preview
        """
        logger.info(f"Lightning: {payload.action} on {payload.entity}")
        if skill_prompt:
            logger.debug(f"Lightning using skill prompt ({len(skill_prompt)} chars)")
        
        try:
            # Route to appropriate handler
            if payload.action == ActionType.CONVERT:
                return await self._handle_lead_conversion(payload, user_confirmed)
            elif payload.action in (ActionType.ADD_LINE_ITEM, ActionType.UPDATE_LINE_ITEM,
                                    ActionType.REMOVE_LINE_ITEM, ActionType.SUBMIT,
                                    ActionType.ACCEPT, ActionType.REJECT, ActionType.CLONE):
                return await self._handle_quote_operation(payload, user_confirmed)
            elif payload.action == ActionType.CREATE:
                return await self._handle_create(payload, user_confirmed)
            elif payload.action == ActionType.UPDATE:
                return await self._handle_update(payload, user_confirmed)
            elif payload.action == ActionType.BULK_UPDATE:
                return await self._handle_bulk_update(payload, user_confirmed)
            elif payload.action == ActionType.DELETE:
                return await self._handle_delete(payload, user_confirmed)
            else:
                return LightningResponse(
                    status=ResponseStatus.ERROR,
                    action=str(payload.action),
                    entity=payload.entity,
                    error_code="UNKNOWN_ACTION",
                    error_message=f"Unknown action: {payload.action}",
                )
        except Exception as e:
            logger.error(f"Lightning error: {e}")
            return LightningResponse(
                status=ResponseStatus.ERROR,
                action=str(payload.action),
                entity=payload.entity,
                error_code="EXECUTION_ERROR",
                error_message=str(e),
            )
    
    async def _handle_create(
        self,
        payload: LightningPayload,
        user_confirmed: bool,
    ) -> LightningResponse:
        """Handle CREATE operations."""
        db = await self._get_db()
        validation = await self._get_validation()
        
        # Validate
        result = await validation.validate_mutation(
            entity_type=payload.entity,
            action="create",
            changes=payload.changes,
        )
        
        if not result.is_valid:
            return LightningResponse(
                status=ResponseStatus.VALIDATION_FAILED,
                action="create",
                entity=payload.entity,
                validation_passed=False,
                validation_errors=result.errors,
                validation_warnings=result.warnings,
            )
        
        # Dry-run preview
        if payload.validation.get("dry_run", True) and not user_confirmed:
            return LightningResponse(
                status=ResponseStatus.PREVIEW,
                action="create",
                entity=payload.entity,
                would_affect={
                    "proposed_values": payload.changes,
                },
                validation_passed=True,
                validation_warnings=result.warnings,
                awaiting_confirmation=True,
            )
        
        # Execute
        write_result = await db.create_entity(
            entity_type=pluralize_entity(payload.entity),
            data=payload.changes,
            dry_run=False,
        )
        
        return LightningResponse(
            status=ResponseStatus.SUCCESS,
            action="create",
            entity=payload.entity,
            affected_ids=write_result.affected_ids,
            rows_affected=write_result.affected_rows,
            changes_applied=write_result.changes_applied,
            transaction_id=write_result.transaction_id,
            metadata={"executed_at": datetime.now().isoformat()},
        )
    
    async def _handle_update(
        self,
        payload: LightningPayload,
        user_confirmed: bool,
    ) -> LightningResponse:
        """Handle UPDATE operations."""
        db = await self._get_db()
        validation = await self._get_validation()
        
        if not payload.target_id:
            return LightningResponse(
                status=ResponseStatus.ERROR,
                action="update",
                entity=payload.entity,
                error_code="MISSING_TARGET_ID",
                error_message="target_id is required for update operations",
            )
        
        # Fetch current values (select-before-update)
        table = pluralize_entity(payload.entity)
        current = await db.fetch_by_id(table, payload.target_id)
        
        if not current:
            return LightningResponse(
                status=ResponseStatus.ERROR,
                action="update",
                entity=payload.entity,
                error_code="NOT_FOUND",
                error_message=f"{payload.entity} with id {payload.target_id} not found",
            )
        
        # Validate
        result = await validation.validate_mutation(
            entity_type=payload.entity,
            action="update",
            changes=payload.changes,
            current_values=current,
        )
        
        if not result.is_valid:
            return LightningResponse(
                status=ResponseStatus.VALIDATION_FAILED,
                action="update",
                entity=payload.entity,
                validation_passed=False,
                validation_errors=result.errors,
                validation_warnings=result.warnings,
            )
        
        # Dry-run preview
        if payload.validation.get("dry_run", True) and not user_confirmed:
            current_values = {k: current.get(k) for k in payload.changes.keys()}
            return LightningResponse(
                status=ResponseStatus.PREVIEW,
                action="update",
                entity=payload.entity,
                affected_ids=[payload.target_id],
                would_affect={
                    "current_values": current_values,
                    "proposed_values": payload.changes,
                },
                validation_passed=True,
                validation_warnings=result.warnings,
                awaiting_confirmation=True,
            )
        
        # Execute
        write_result = await db.update_entity(
            entity_type=table,
            entity_id=payload.target_id,
            changes=payload.changes,
            dry_run=False,
        )
        
        return LightningResponse(
            status=ResponseStatus.SUCCESS,
            action="update",
            entity=payload.entity,
            affected_ids=write_result.affected_ids,
            rows_affected=write_result.affected_rows,
            changes_applied=write_result.changes_applied,
            transaction_id=write_result.transaction_id,
            metadata={"executed_at": datetime.now().isoformat()},
        )
    
    async def _handle_bulk_update(
        self,
        payload: LightningPayload,
        user_confirmed: bool,
    ) -> LightningResponse:
        """Handle BULK_UPDATE operations."""
        if not payload.target_ids:
            return LightningResponse(
                status=ResponseStatus.ERROR,
                action="bulk_update",
                entity=payload.entity,
                error_code="MISSING_TARGET_IDS",
                error_message="target_ids is required for bulk operations",
            )
        
        max_rows = payload.validation.get("max_affected_rows", 50)
        if len(payload.target_ids) > max_rows:
            return LightningResponse(
                status=ResponseStatus.VALIDATION_FAILED,
                action="bulk_update",
                entity=payload.entity,
                validation_passed=False,
                validation_errors=[f"Bulk operation exceeds max rows ({len(payload.target_ids)} > {max_rows})"],
            )
        
        # Dry-run preview
        if payload.validation.get("dry_run", True) and not user_confirmed:
            return LightningResponse(
                status=ResponseStatus.PREVIEW,
                action="bulk_update",
                entity=payload.entity,
                affected_ids=payload.target_ids,
                rows_affected=len(payload.target_ids),
                would_affect={
                    "count": len(payload.target_ids),
                    "proposed_values": payload.changes,
                },
                awaiting_confirmation=True,
            )
        
        # Execute each update in transaction
        db = await self._get_db()
        ops = [
            {"action": "update", "entity": pluralize_entity(payload.entity), "entity_id": tid, "changes": payload.changes}
            for tid in payload.target_ids
        ]
        
        result = await db.execute_transaction(ops, dry_run=False)
        
        return LightningResponse(
            status=ResponseStatus.SUCCESS,
            action="bulk_update",
            entity=payload.entity,
            affected_ids=result.affected_ids,
            rows_affected=result.affected_rows,
            transaction_id=result.transaction_id,
        )
    
    async def _handle_delete(
        self,
        payload: LightningPayload,
        user_confirmed: bool,
    ) -> LightningResponse:
        """
        Handle DELETE operations.
        
        Uses soft delete (status = inactive) for entities with status column.
        For entities without status column (e.g., quote_line_items), performs hard delete.
        """
        # Entities that support soft delete via status column
        soft_delete_entities = {
            "account", "accounts", "contact", "contacts", 
            "lead", "leads", "opportunity", "opportunities",
            "quote", "quotes", "activity", "activities",
            "case", "cases", "campaign", "campaigns",
        }
        
        entity_lower = payload.entity.lower()
        
        if entity_lower in soft_delete_entities:
            # Soft delete - set status to inactive
            payload.changes = {"status": "Inactive"}
            return await self._handle_update(payload, user_confirmed)
        else:
            # Hard delete for entities without status (e.g., quote_line_items)
            if not payload.target_id:
                return LightningResponse(
                    status=ResponseStatus.ERROR,
                    action="delete",
                    entity=payload.entity,
                    error_code="MISSING_TARGET_ID",
                    error_message="target_id is required for delete operations",
                )
            
            db = await self._get_db()
            table = pluralize_entity(payload.entity)
            
            # Fetch to confirm existence
            current = await db.fetch_by_id(table, payload.target_id)
            if not current:
                return LightningResponse(
                    status=ResponseStatus.ERROR,
                    action="delete",
                    entity=payload.entity,
                    error_code="NOT_FOUND",
                    error_message=f"{payload.entity} with id {payload.target_id} not found",
                )
            
            # Dry-run preview
            if payload.validation.get("dry_run", True) and not user_confirmed:
                return LightningResponse(
                    status=ResponseStatus.PREVIEW,
                    action="delete",
                    entity=payload.entity,
                    affected_ids=[payload.target_id],
                    would_affect={
                        "action": "DELETE (permanent)",
                        "current_values": current,
                    },
                    awaiting_confirmation=True,
                )
            
            # Execute hard delete
            from ..utils import get_id_column
            id_col = get_id_column(table)
            
            async with db.get_connection() as conn:
                async with conn.transaction():
                    await conn.execute(
                        f"DELETE FROM {table} WHERE {id_col} = $1",
                        payload.target_id,
                    )
            
            return LightningResponse(
                status=ResponseStatus.SUCCESS,
                action="delete",
                entity=payload.entity,
                affected_ids=[payload.target_id],
                rows_affected=1,
                changes_applied={"deleted": True},
            )
    
    async def _handle_lead_conversion(
        self,
        payload: LightningPayload,
        user_confirmed: bool,
    ) -> LightningResponse:
        """
        Handle lead conversion workflow.
        
        Creates account, contact, opportunity in atomic transaction.
        """
        db = await self._get_db()
        
        if not payload.target_id:
            return LightningResponse(
                status=ResponseStatus.ERROR,
                action="convert",
                entity="lead",
                error_code="MISSING_LEAD_ID",
                error_message="lead_id (target_id) is required for conversion",
            )
        
        # Fetch lead
        lead = await db.fetch_by_id("leads", payload.target_id)
        if not lead:
            return LightningResponse(
                status=ResponseStatus.ERROR,
                action="convert",
                entity="lead",
                error_code="LEAD_NOT_FOUND",
                error_message=f"Lead {payload.target_id} not found",
            )
        
        # Validate lead status
        if lead.get("is_converted"):
            return LightningResponse(
                status=ResponseStatus.ERROR,
                action="convert",
                entity="lead",
                error_code="ALREADY_CONVERTED",
                error_message=f"Lead was already converted on {lead.get('converted_date')}",
            )
        
        allowed_statuses = payload.validation.get("lead_status_check", LEAD_CONVERSION_ALLOWED)
        if lead.get("lead_status") not in allowed_statuses:
            return LightningResponse(
                status=ResponseStatus.VALIDATION_FAILED,
                action="convert",
                entity="lead",
                validation_passed=False,
                validation_errors=[
                    f"Lead status must be one of {allowed_statuses}, got: {lead.get('lead_status')}"
                ],
            )
        
        # Build conversion preview
        changes = payload.changes
        create_account = changes.get("create_account", True)
        create_contact = changes.get("create_contact", True)
        create_opportunity = changes.get("create_opportunity", True)
        
        would_create = {}
        
        if create_account:
            would_create["account"] = {
                "account_name": lead.get("company_name"),
                "industry": lead.get("industry"),
                "website": lead.get("website"),
                "phone": lead.get("phone"),
                "owner_id": lead.get("owner_id"),
            }
        
        if create_contact:
            would_create["contact"] = {
                "first_name": lead.get("first_name"),
                "last_name": lead.get("last_name"),
                "email": self._redact_email(lead.get("email")),
                "title": lead.get("title"),
                "owner_id": lead.get("owner_id"),
            }
        
        if create_opportunity:
            opp_name = changes.get("opportunity_name") or f"{lead.get('company_name')} - Opportunity"
            would_create["opportunity"] = {
                "opportunity_name": opp_name,
                "amount": changes.get("opportunity_amount", 0),
                "stage": changes.get("opportunity_stage", "Qualification"),
                "close_date": changes.get("opportunity_close_date"),
                "lead_source": lead.get("lead_source"),
            }
        
        # Dry-run preview
        if payload.validation.get("dry_run", True) and not user_confirmed:
            return LightningResponse(
                status=ResponseStatus.PREVIEW,
                action="convert",
                entity="lead",
                affected_ids=[payload.target_id],
                would_affect={
                    "would_create": would_create,
                    "lead_update": {
                        "is_converted": True,
                        "lead_status": "Converted",
                    },
                },
                validation_passed=True,
                awaiting_confirmation=True,
            )
        
        # Execute conversion in transaction - must create entities in order to link them
        created_ids = {"account": None, "contact": None, "opportunity": None}
        
        try:
            async with db.get_connection() as conn:
                async with conn.transaction():
                    # 1. Create account first (if requested) - we need its ID for other entities
                    if create_account:
                        account_result = await db.create_entity(
                            entity_type="accounts",
                            data={
                                "account_name": lead.get("company_name"),
                                "industry": lead.get("industry"),
                                "website": lead.get("website"),
                                "phone": lead.get("phone"),
                                "owner_id": lead.get("owner_id"),
                                "lead_source": lead.get("lead_source"),
                            },
                            dry_run=False,
                            conn=conn,
                        )
                        created_ids["account"] = account_result.affected_ids[0] if account_result.affected_ids else None
                    
                    # 2. Create contact linked to account
                    if create_contact:
                        contact_data = {
                            "first_name": lead.get("first_name"),
                            "last_name": lead.get("last_name"),
                            "email": lead.get("email"),
                            "phone_business": lead.get("phone"),
                            "title": lead.get("title"),
                            "owner_id": lead.get("owner_id"),
                        }
                        # Link to account if created
                        if created_ids["account"]:
                            contact_data["account_id"] = created_ids["account"]
                        
                        contact_result = await db.create_entity(
                            entity_type="contacts",
                            data=contact_data,
                            dry_run=False,
                            conn=conn,
                        )
                        created_ids["contact"] = contact_result.affected_ids[0] if contact_result.affected_ids else None
                    
                    # 3. Create opportunity linked to account and contact
                    if create_opportunity:
                        opp_data = {
                            "opportunity_name": changes.get("opportunity_name") or f"{lead.get('company_name')} - Opportunity",
                            "amount": changes.get("opportunity_amount", 0),
                            "stage": changes.get("opportunity_stage", "Qualification"),
                            "close_date": changes.get("opportunity_close_date"),
                            "lead_source": lead.get("lead_source"),
                            "owner_id": lead.get("owner_id"),
                        }
                        # Link to account and contact if created
                        if created_ids["account"]:
                            opp_data["account_id"] = created_ids["account"]
                        if created_ids["contact"]:
                            opp_data["primary_contact_id"] = created_ids["contact"]
                        
                        opp_result = await db.create_entity(
                            entity_type="opportunities",
                            data=opp_data,
                            dry_run=False,
                            conn=conn,
                        )
                        created_ids["opportunity"] = opp_result.affected_ids[0] if opp_result.affected_ids else None
                    
                    # 4. Update lead as converted with references to created entities
                    lead_update = {
                        "is_converted": True,
                        "lead_status": "Converted",
                        "converted_date": datetime.now(),
                    }
                    if created_ids["account"]:
                        lead_update["converted_account_id"] = created_ids["account"]
                    if created_ids["contact"]:
                        lead_update["converted_contact_id"] = created_ids["contact"]
                    if created_ids["opportunity"]:
                        lead_update["converted_opportunity_id"] = created_ids["opportunity"]
                    
                    await db.update_entity(
                        entity_type="leads",
                        entity_id=payload.target_id,
                        changes=lead_update,
                        dry_run=False,
                        conn=conn,
                    )
            
            all_created = [eid for eid in created_ids.values() if eid]
            
            return LightningResponse(
                status=ResponseStatus.SUCCESS,
                action="convert",
                entity="lead",
                affected_ids=[payload.target_id] + all_created,
                rows_affected=1 + len(all_created),
                changes_applied={
                    "created_account_id": created_ids["account"],
                    "created_contact_id": created_ids["contact"],
                    "created_opportunity_id": created_ids["opportunity"],
                    "lead_status": "Converted",
                },
                transaction_id=f"txn_convert_{payload.target_id[:8]}",
                metadata={
                    "executed_at": datetime.now().isoformat(),
                    "lead_id": payload.target_id,
                },
            )
            
        except Exception as e:
            return LightningResponse(
                status=ResponseStatus.ERROR,
                action="convert",
                entity="lead",
                error_code="CONVERSION_FAILED",
                error_message=str(e),
                rollback_performed=True,
            )
    
    async def _handle_quote_operation(
        self,
        payload: LightningPayload,
        user_confirmed: bool,
    ) -> LightningResponse:
        """Handle quote builder operations."""
        db = await self._get_db()
        
        if payload.action == ActionType.SUBMIT:
            return await self._quote_status_change(
                payload, user_confirmed,
                from_status=["Draft"],
                to_status="Pending",
            )
        elif payload.action == ActionType.ACCEPT:
            return await self._quote_status_change(
                payload, user_confirmed,
                from_status=["Pending"],
                to_status="Accepted",
            )
        elif payload.action == ActionType.REJECT:
            return await self._quote_status_change(
                payload, user_confirmed,
                from_status=["Pending"],
                to_status="Rejected",
            )
        else:
            return LightningResponse(
                status=ResponseStatus.ERROR,
                action=str(payload.action),
                entity="quote",
                error_code="NOT_IMPLEMENTED",
                error_message=f"Quote action {payload.action} not yet implemented",
            )
    
    async def _quote_status_change(
        self,
        payload: LightningPayload,
        user_confirmed: bool,
        from_status: list[str],
        to_status: str,
    ) -> LightningResponse:
        """Handle quote status transitions."""
        db = await self._get_db()
        
        if not payload.target_id:
            return LightningResponse(
                status=ResponseStatus.ERROR,
                action=str(payload.action),
                entity="quote",
                error_code="MISSING_QUOTE_ID",
                error_message="quote_id (target_id) is required",
            )
        
        quote = await db.fetch_by_id("quotes", payload.target_id)
        if not quote:
            return LightningResponse(
                status=ResponseStatus.ERROR,
                action=str(payload.action),
                entity="quote",
                error_code="QUOTE_NOT_FOUND",
                error_message=f"Quote {payload.target_id} not found",
            )
        
        current_status = quote.get("status")
        if current_status not in from_status:
            return LightningResponse(
                status=ResponseStatus.VALIDATION_FAILED,
                action=str(payload.action),
                entity="quote",
                validation_passed=False,
                validation_errors=[
                    f"Cannot {payload.action.value} quote with status '{current_status}'. Required: {from_status}"
                ],
            )
        
        # Dry-run preview
        if payload.validation.get("dry_run", True) and not user_confirmed:
            return LightningResponse(
                status=ResponseStatus.PREVIEW,
                action=str(payload.action),
                entity="quote",
                affected_ids=[payload.target_id],
                would_affect={
                    "current_values": {"status": current_status},
                    "proposed_values": {"status": to_status},
                },
                awaiting_confirmation=True,
            )
        
        # Execute
        result = await db.update_entity(
            entity_type="quotes",
            entity_id=payload.target_id,
            changes={"status": to_status},
            dry_run=False,
        )
        
        return LightningResponse(
            status=ResponseStatus.SUCCESS,
            action=str(payload.action),
            entity="quote",
            affected_ids=[payload.target_id],
            rows_affected=1,
            changes_applied={"status": {"old": current_status, "new": to_status}},
            transaction_id=result.transaction_id,
        )
    
    def _redact_email(self, email: str) -> str:
        """Redact email for preview."""
        if not email or "@" not in email:
            return email or "[REDACTED]"
        parts = email.split("@")
        domain_parts = parts[1].split(".")
        return f"{parts[0][0]}***@{domain_parts[0][0]}***.{domain_parts[-1]}"
    
    # ==========================================================================
    # Query Parsing - Extract payload from natural language
    # ==========================================================================
    
    def parse_query(self, query: str, entity_type: str = None) -> Optional[LightningPayload]:
        """
        Parse a natural language query into a Lightning payload.
        
        This is a simple parser - in production you'd use an LLM for this.
        """
        query_lower = query.lower()
        
        # Detect action
        if re.search(r"\b(convert|conversion)\b", query_lower):
            return self._parse_conversion_query(query)
        elif re.search(r"\b(create|add|new)\b", query_lower):
            return self._parse_create_query(query, entity_type)
        elif re.search(r"\b(update|change|set|move)\b", query_lower):
            return self._parse_update_query(query, entity_type)
        elif re.search(r"\b(submit|send for approval)\b", query_lower):
            return self._parse_quote_action(query, ActionType.SUBMIT)
        elif re.search(r"\b(accept|approve)\b", query_lower):
            return self._parse_quote_action(query, ActionType.ACCEPT)
        elif re.search(r"\b(reject|decline)\b", query_lower):
            return self._parse_quote_action(query, ActionType.REJECT)
        
        return None
    
    def _parse_conversion_query(self, query: str) -> LightningPayload:
        """Parse lead conversion query."""
        # Extract lead ID if mentioned
        lead_id_match = re.search(r"lead[- ]?(?:id[: ]?)?([a-zA-Z0-9-]+)", query, re.I)
        lead_id = lead_id_match.group(1) if lead_id_match else None
        
        return LightningPayload(
            action=ActionType.CONVERT,
            entity="lead",
            target_id=lead_id,
            changes={
                "create_account": True,
                "create_contact": True,
                "create_opportunity": True,
            },
            validation={
                "dry_run": True,
                "lead_status_check": LEAD_CONVERSION_ALLOWED,
                "not_already_converted": True,
                "require_confirmation": True,
            },
        )
    
    def _parse_create_query(self, query: str, entity_type: str) -> LightningPayload:
        """Parse create query."""
        return LightningPayload(
            action=ActionType.CREATE,
            entity=entity_type or "unknown",
            changes={},
            validation={"dry_run": True, "require_confirmation": True},
        )
    
    def _parse_update_query(self, query: str, entity_type: str) -> LightningPayload:
        """Parse update query."""
        # Try to extract stage changes
        stage_match = re.search(r"stage\s+(?:to\s+)?['\"]?(\w+)['\"]?", query, re.I)
        changes = {}
        if stage_match:
            changes["stage"] = stage_match.group(1)
        
        return LightningPayload(
            action=ActionType.UPDATE,
            entity=entity_type or "opportunity",
            changes=changes,
            validation={"dry_run": True, "require_confirmation": True},
        )
    
    def _parse_quote_action(self, query: str, action: ActionType) -> LightningPayload:
        """Parse quote action query."""
        quote_id_match = re.search(r"quote[- ]?(?:id[: ]?)?([a-zA-Z0-9-]+)", query, re.I)
        quote_id = quote_id_match.group(1) if quote_id_match else None
        
        return LightningPayload(
            action=action,
            entity="quote",
            target_id=quote_id,
            validation={"dry_run": True, "require_confirmation": True},
        )


# Singleton
_lightning_agent: Optional[LightningAgent] = None


def get_lightning_agent() -> LightningAgent:
    """Get or create Lightning agent singleton."""
    global _lightning_agent
    if _lightning_agent is None:
        _lightning_agent = LightningAgent()
    return _lightning_agent
