"""
CRM Validation Engine.

Implements validation rules from references/validation-checks.md:
- Enum validations
- Range validations  
- Required field validations
- Foreign key validations
- Stage transition rules

Used by Lightning agent before write operations.
"""

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional
from uuid import UUID

logger = logging.getLogger(__name__)


# =============================================================================
# Enum Definitions
# =============================================================================

ACCOUNT_STATUS = ["Active", "Inactive"]
ACCOUNT_TYPE = ["Customer", "Partner", "Prospect", "Competitor", "Other"]
CONTACT_STATUS = ["Active", "Inactive"]
LEAD_STATUS = ["New", "Contacted", "Qualified", "Unqualified", "Converted"]
LEAD_RATING = ["Hot", "Warm", "Cold"]
OPPORTUNITY_STAGE = [
    "Prospecting",
    "Qualification", 
    "Needs Analysis",
    "Value Proposition",
    "Proposal",
    "Negotiation",
    "Closed Won",
    "Closed Lost",
]
ACTIVITY_TYPE = ["Task", "Call", "Email", "Meeting", "Note"]
ACTIVITY_STATUS = ["Open", "In Progress", "Completed", "Cancelled"]
ACTIVITY_PRIORITY = ["Low", "Normal", "High"]
CASE_STATUS = ["New", "Working", "Escalated", "Closed"]
CASE_PRIORITY = ["Low", "Medium", "High", "Critical"]
QUOTE_STATUS = ["Draft", "Pending", "Accepted", "Rejected", "Expired"]
CAMPAIGN_STATUS = ["Planned", "Active", "Completed", "Aborted"]
TOUCHPOINT_TYPE = ["Call", "Meeting", "Email", "Demo", "Presentation", "Site Visit"]

# Entity -> Field -> Valid values
ENUM_FIELDS = {
    "accounts": {
        "status": ACCOUNT_STATUS,
        "account_type": ACCOUNT_TYPE,
    },
    "contacts": {
        "status": CONTACT_STATUS,
    },
    "leads": {
        "lead_status": LEAD_STATUS,
        "lead_rating": LEAD_RATING,
    },
    "opportunities": {
        "stage": OPPORTUNITY_STAGE,
    },
    "activities": {
        "activity_type": ACTIVITY_TYPE,
        "status": ACTIVITY_STATUS,
        "priority": ACTIVITY_PRIORITY,
    },
    "cases": {
        "status": CASE_STATUS,
        "priority": CASE_PRIORITY,
    },
    "quotes": {
        "status": QUOTE_STATUS,
    },
    "campaigns": {
        "status": CAMPAIGN_STATUS,
    },
    "touchpoints": {
        "touchpoint_type": TOUCHPOINT_TYPE,
    },
}


# =============================================================================
# Range Definitions
# =============================================================================

# Entity -> Field -> (min, max)
RANGE_FIELDS = {
    "opportunities": {
        "probability": (0, 100),
        "amount": (0, 999999999999.99),
    },
    "accounts": {
        "annual_revenue": (0, 999999999999.99),
        "employee_count": (0, 10000000),
    },
    "leads": {
        "annual_revenue": (0, 999999999999.99),
        "employee_count": (0, 10000000),
    },
    "touchpoints": {
        "engagement_score": (1, 10),
        "duration_minutes": (0, 1440),
    },
    "activities": {
        "duration_minutes": (0, 1440),
    },
}


# =============================================================================
# Required Fields for CREATE
# =============================================================================

REQUIRED_FIELDS = {
    "accounts": ["account_name"],
    "contacts": ["first_name", "last_name"],
    "leads": ["last_name"],
    "opportunities": ["opportunity_name", "stage"],
    "activities": ["activity_type", "subject"],
    "cases": ["case_number", "subject"],
    "quotes": ["quote_number", "quote_name"],
    "quote_line_items": ["quote_id", "product_id", "quantity", "unit_price"],
    "touchpoints": ["touchpoint_type", "subject", "touchpoint_date"],
    "campaigns": ["campaign_name"],
}


# =============================================================================
# Foreign Key Mappings
# =============================================================================

# Entity -> Field -> (referenced_table, referenced_column)
FK_MAPPINGS = {
    "accounts": {
        "owner_id": ("users", "user_id"),
        "parent_account_id": ("accounts", "account_id"),
        "created_by": ("users", "user_id"),
        "modified_by": ("users", "user_id"),
    },
    "contacts": {
        "account_id": ("accounts", "account_id"),
        "owner_id": ("users", "user_id"),
        "reports_to_id": ("contacts", "contact_id"),
    },
    "leads": {
        "owner_id": ("users", "user_id"),
        "converted_account_id": ("accounts", "account_id"),
        "converted_contact_id": ("contacts", "contact_id"),
        "converted_opportunity_id": ("opportunities", "opportunity_id"),
    },
    "opportunities": {
        "account_id": ("accounts", "account_id"),
        "primary_contact_id": ("contacts", "contact_id"),
        "owner_id": ("users", "user_id"),
        "campaign_id": ("campaigns", "campaign_id"),
        "competitor_id": ("accounts", "account_id"),
    },
    "activities": {
        "owner_id": ("users", "user_id"),
        "assigned_to_id": ("users", "user_id"),
    },
    "touchpoints": {
        "lead_id": ("leads", "lead_id"),
        "opportunity_id": ("opportunities", "opportunity_id"),
        "account_id": ("accounts", "account_id"),
        "contact_id": ("contacts", "contact_id"),
        "owner_id": ("users", "user_id"),
        "created_by": ("users", "user_id"),
    },
    "cases": {
        "account_id": ("accounts", "account_id"),
        "contact_id": ("contacts", "contact_id"),
        "owner_id": ("users", "user_id"),
        "parent_case_id": ("cases", "case_id"),
    },
    "quotes": {
        "opportunity_id": ("opportunities", "opportunity_id"),
        "account_id": ("accounts", "account_id"),
        "contact_id": ("contacts", "contact_id"),
        "owner_id": ("users", "user_id"),
    },
    "quote_line_items": {
        "quote_id": ("quotes", "quote_id"),
        "product_id": ("products", "product_id"),
    },
    "campaigns": {
        "parent_campaign_id": ("campaigns", "campaign_id"),
        "owner_id": ("users", "user_id"),
    },
}


# =============================================================================
# Stage Transition Rules
# =============================================================================

OPPORTUNITY_STAGE_TRANSITIONS = {
    "Prospecting": ["Qualification", "Closed Lost"],
    "Qualification": ["Needs Analysis", "Prospecting", "Closed Lost"],
    "Needs Analysis": ["Value Proposition", "Qualification", "Closed Lost"],
    "Value Proposition": ["Proposal", "Needs Analysis", "Closed Lost"],
    "Proposal": ["Negotiation", "Value Proposition", "Closed Lost"],
    "Negotiation": ["Closed Won", "Closed Lost", "Proposal"],
    "Closed Won": [],  # Terminal state
    "Closed Lost": ["Prospecting"],  # Can reopen
}

LEAD_STATUS_TRANSITIONS = {
    "New": ["Contacted", "Qualified", "Unqualified"],
    "Contacted": ["Qualified", "Unqualified", "New"],
    "Qualified": ["Converted", "Unqualified", "Contacted"],
    "Unqualified": ["Contacted", "New"],
    "Converted": [],  # Terminal state
}

LEAD_CONVERSION_ALLOWED = ["Qualified", "Contacted"]

QUOTE_STATUS_TRANSITIONS = {
    "Draft": ["Pending"],
    "Pending": ["Accepted", "Rejected", "Expired"],
    "Accepted": [],  # Terminal state
    "Rejected": [],  # Can clone to new Draft
    "Expired": [],   # Can clone to new Draft
}

QUOTE_MODIFIABLE = ["Draft"]


# =============================================================================
# Validation Result
# =============================================================================

@dataclass
class ValidationResult:
    """Result of validation checks."""
    is_valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    field_errors: dict[str, str] = field(default_factory=dict)
    
    def add_error(self, message: str, field: Optional[str] = None) -> None:
        self.errors.append(message)
        if field:
            self.field_errors[field] = message
        self.is_valid = False
    
    def add_warning(self, message: str) -> None:
        self.warnings.append(message)
    
    def merge(self, other: "ValidationResult") -> None:
        self.errors.extend(other.errors)
        self.warnings.extend(other.warnings)
        self.field_errors.update(other.field_errors)
        if not other.is_valid:
            self.is_valid = False
    
    def to_dict(self) -> dict:
        return {
            "is_valid": self.is_valid,
            "errors": self.errors,
            "warnings": self.warnings,
            "field_errors": self.field_errors,
        }


# =============================================================================
# Validation Engine
# =============================================================================

class ValidationEngine:
    """
    CRM validation engine for write operations.
    
    Validates:
    - Enum values
    - Range constraints
    - Required fields (for creates)
    - Foreign key existence
    - Stage transitions
    
    Usage:
        from src.tools.database import get_db_tools
        
        engine = ValidationEngine(db=await get_db_tools())
        result = await engine.validate_mutation(
            entity_type="opportunities",
            action="update",
            changes={"stage": "Proposal"},
            entity_id="opp-123",
        )
        
        if not result.is_valid:
            print(result.errors)
    """
    
    def __init__(self, db=None):
        """
        Initialize validation engine.
        
        Args:
            db: DatabaseTools instance for FK checks. If None, FK checks are skipped.
        """
        self.db = db
    
    async def validate_mutation(
        self,
        entity_type: str,
        action: str,  # "create", "update", "delete"
        changes: dict,
        entity_id: Optional[str] = None,
        current_values: Optional[dict] = None,
    ) -> ValidationResult:
        """
        Validate a mutation operation.
        
        Args:
            entity_type: Table name (accounts, contacts, etc.)
            action: Operation type (create, update, delete)
            changes: Field changes to apply
            entity_id: Target entity ID (required for update/delete)
            current_values: Current entity values (optional, fetched if needed)
        
        Returns:
            ValidationResult with errors and warnings
        """
        result = ValidationResult(is_valid=True)
        
        # 1. Required fields (for creates)
        if action == "create":
            self._validate_required_fields(entity_type, changes, result)
        
        # 2. Enum validation
        self._validate_enums(entity_type, changes, result)
        
        # 3. Range validation
        self._validate_ranges(entity_type, changes, result)
        
        # 4. FK validation (if db available)
        if self.db:
            await self._validate_foreign_keys(entity_type, changes, result)
        
        # 5. Stage transition validation
        if current_values or (entity_id and self.db):
            await self._validate_stage_transitions(
                entity_type, changes, entity_id, current_values, result
            )
        
        # 6. Entity-specific validations
        await self._validate_entity_specific(
            entity_type, action, changes, entity_id, result
        )
        
        logger.info(
            f"Validation result for {action} on {entity_type}: "
            f"valid={result.is_valid}, errors={len(result.errors)}, warnings={len(result.warnings)}"
        )
        
        return result
    
    def _validate_required_fields(
        self,
        entity_type: str,
        changes: dict,
        result: ValidationResult,
    ) -> None:
        """Check required fields are present for creates."""
        required = REQUIRED_FIELDS.get(entity_type, [])
        for field in required:
            if field not in changes or changes[field] is None or changes[field] == "":
                result.add_error(f"Required field '{field}' is missing", field)
    
    def _validate_enums(
        self,
        entity_type: str,
        changes: dict,
        result: ValidationResult,
    ) -> None:
        """Validate enum field values."""
        enum_fields = ENUM_FIELDS.get(entity_type, {})
        for field, valid_values in enum_fields.items():
            if field in changes:
                value = changes[field]
                if value not in valid_values:
                    result.add_error(
                        f"Invalid value '{value}' for {field}. "
                        f"Must be one of: {', '.join(valid_values)}",
                        field,
                    )
    
    def _validate_ranges(
        self,
        entity_type: str,
        changes: dict,
        result: ValidationResult,
    ) -> None:
        """Validate numeric range constraints."""
        range_fields = RANGE_FIELDS.get(entity_type, {})
        for field, (min_val, max_val) in range_fields.items():
            if field in changes:
                value = changes[field]
                try:
                    num_value = float(value)
                    if num_value < min_val or num_value > max_val:
                        result.add_error(
                            f"{field} must be between {min_val} and {max_val}, got {value}",
                            field,
                        )
                except (ValueError, TypeError):
                    result.add_error(f"{field} must be a number, got {type(value).__name__}", field)
    
    async def _validate_foreign_keys(
        self,
        entity_type: str,
        changes: dict,
        result: ValidationResult,
    ) -> None:
        """Validate foreign key references exist."""
        fk_fields = FK_MAPPINGS.get(entity_type, {})
        for field, (ref_table, ref_column) in fk_fields.items():
            if field in changes and changes[field] is not None:
                fk_value = changes[field]
                try:
                    exists = await self.db.validate_fk_exists(ref_table, fk_value)
                    if not exists:
                        result.add_error(
                            f"Referenced {field} '{fk_value}' does not exist in {ref_table}",
                            field,
                        )
                except Exception as e:
                    logger.warning(f"FK validation error for {field}: {e}")
                    result.add_warning(f"Could not validate {field} reference")
    
    async def _validate_stage_transitions(
        self,
        entity_type: str,
        changes: dict,
        entity_id: Optional[str],
        current_values: Optional[dict],
        result: ValidationResult,
    ) -> None:
        """Validate stage/status transitions are allowed."""
        # Opportunity stage transitions
        if entity_type == "opportunities" and "stage" in changes:
            new_stage = changes["stage"]
            
            # Get current stage
            if current_values:
                current_stage = current_values.get("stage")
            elif entity_id and self.db:
                try:
                    entity = await self.db.fetch_by_id("opportunities", entity_id)
                    current_stage = entity.get("stage") if entity else None
                except Exception:
                    current_stage = None
            else:
                current_stage = None
            
            if current_stage and current_stage != new_stage:
                allowed = OPPORTUNITY_STAGE_TRANSITIONS.get(current_stage, [])
                if new_stage not in allowed:
                    result.add_error(
                        f"Cannot transition opportunity from '{current_stage}' to '{new_stage}'. "
                        f"Allowed transitions: {', '.join(allowed) if allowed else 'none (terminal state)'}",
                        "stage",
                    )
        
        # Lead status transitions
        if entity_type == "leads" and "lead_status" in changes:
            new_status = changes["lead_status"]
            
            if current_values:
                current_status = current_values.get("lead_status")
            elif entity_id and self.db:
                try:
                    entity = await self.db.fetch_by_id("leads", entity_id)
                    current_status = entity.get("lead_status") if entity else None
                except Exception:
                    current_status = None
            else:
                current_status = None
            
            if current_status and current_status != new_status:
                allowed = LEAD_STATUS_TRANSITIONS.get(current_status, [])
                if new_status not in allowed:
                    result.add_error(
                        f"Cannot transition lead from '{current_status}' to '{new_status}'. "
                        f"Allowed transitions: {', '.join(allowed) if allowed else 'none (terminal state)'}",
                        "lead_status",
                    )
        
        # Quote status transitions
        if entity_type == "quotes" and "status" in changes:
            new_status = changes["status"]
            
            if current_values:
                current_status = current_values.get("status")
            elif entity_id and self.db:
                try:
                    entity = await self.db.fetch_by_id("quotes", entity_id)
                    current_status = entity.get("status") if entity else None
                except Exception:
                    current_status = None
            else:
                current_status = None
            
            if current_status and current_status != new_status:
                allowed = QUOTE_STATUS_TRANSITIONS.get(current_status, [])
                if new_status not in allowed:
                    result.add_error(
                        f"Cannot transition quote from '{current_status}' to '{new_status}'. "
                        f"Allowed transitions: {', '.join(allowed) if allowed else 'none (terminal state)'}",
                        "status",
                    )
    
    async def _validate_entity_specific(
        self,
        entity_type: str,
        action: str,
        changes: dict,
        entity_id: Optional[str],
        result: ValidationResult,
    ) -> None:
        """Entity-specific validation rules."""
        # Quote line items
        if entity_type == "quote_line_items":
            if "quantity" in changes:
                qty = changes["quantity"]
                if isinstance(qty, (int, float)) and qty <= 0:
                    result.add_error("Quantity must be greater than 0", "quantity")
            
            if "discount_percent" in changes:
                discount = changes["discount_percent"]
                if isinstance(discount, (int, float)) and (discount < 0 or discount > 100):
                    result.add_error("Discount percent must be between 0 and 100", "discount_percent")
        
        # Quotes - check modifiable status
        if entity_type == "quotes" and action == "update":
            if entity_id and self.db:
                try:
                    quote = await self.db.fetch_by_id("quotes", entity_id)
                    if quote and quote.get("status") not in QUOTE_MODIFIABLE:
                        result.add_error(
                            f"Quote in '{quote.get('status')}' status cannot be modified. "
                            f"Only quotes in {QUOTE_MODIFIABLE} status can be edited."
                        )
                except Exception:
                    pass
        
        # Lead conversion checks
        if entity_type == "leads" and changes.get("is_converted") is True:
            if entity_id and self.db:
                try:
                    lead = await self.db.fetch_by_id("leads", entity_id)
                    if lead:
                        if lead.get("is_converted"):
                            result.add_error("Lead is already converted")
                        if lead.get("lead_status") not in LEAD_CONVERSION_ALLOWED:
                            result.add_error(
                                f"Lead must be in {LEAD_CONVERSION_ALLOWED} status to convert. "
                                f"Current status: {lead.get('lead_status')}"
                            )
                except Exception:
                    pass
        
        # Touchpoints - require at least one relationship
        if entity_type == "touchpoints" and action == "create":
            relationship_fields = ["lead_id", "opportunity_id", "account_id", "contact_id"]
            has_relationship = any(changes.get(f) for f in relationship_fields)
            if not has_relationship:
                result.add_error(
                    "Touchpoint must be related to at least one of: lead, opportunity, account, or contact"
                )
    
    async def validate_lead_conversion(
        self,
        lead_id: str,
        create_account: bool = True,
        create_opportunity: bool = True,
        existing_account_id: Optional[str] = None,
    ) -> ValidationResult:
        """
        Validate lead conversion prerequisites.
        
        Args:
            lead_id: Lead to convert
            create_account: Whether to create a new account
            create_opportunity: Whether to create an opportunity
            existing_account_id: Existing account to link to (if not creating)
        
        Returns:
            ValidationResult
        """
        result = ValidationResult(is_valid=True)
        
        if not self.db:
            result.add_warning("Database not available for full validation")
            return result
        
        try:
            lead = await self.db.fetch_by_id("leads", lead_id)
            
            if not lead:
                result.add_error(f"Lead '{lead_id}' not found")
                return result
            
            if lead.get("is_converted"):
                result.add_error("Lead is already converted")
            
            if lead.get("lead_status") not in LEAD_CONVERSION_ALLOWED:
                result.add_error(
                    f"Lead must be in {LEAD_CONVERSION_ALLOWED} status. "
                    f"Current: {lead.get('lead_status')}"
                )
            
            if not lead.get("last_name"):
                result.add_error("Lead must have last_name for contact creation")
            
            if create_account and not lead.get("company_name"):
                result.add_error("Lead must have company_name when create_account=True")
            
            if existing_account_id:
                account = await self.db.fetch_by_id("accounts", existing_account_id)
                if not account:
                    result.add_error(f"Account '{existing_account_id}' not found")
            
            # Warning: duplicate check
            if create_account and lead.get("company_name"):
                accounts = await self.db.fetch_entities(
                    entity_type="accounts",
                    filters={"account_name": lead["company_name"]},
                    limit=1,
                )
                if accounts.row_count > 0:
                    result.add_warning(
                        f"An account named '{lead['company_name']}' already exists"
                    )
        
        except Exception as e:
            result.add_error(f"Validation error: {str(e)}")
        
        return result


# Singleton instance
_validation_engine: Optional[ValidationEngine] = None


async def get_validation_engine(db=None) -> ValidationEngine:
    """Get validation engine instance."""
    global _validation_engine
    if _validation_engine is None or db is not None:
        _validation_engine = ValidationEngine(db=db)
    return _validation_engine
