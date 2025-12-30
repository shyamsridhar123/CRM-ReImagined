# Validation Checks Reference

Enum values, status codes, and validation rules for CRM write operations.

**Database:** `crm_db` @ `localhost:5432` (configured in `.env`)

## Enum Validations

### Account Status
```python
ACCOUNT_STATUS = ["Active", "Inactive"]
```

### Account Type
```python
ACCOUNT_TYPE = ["Customer", "Partner", "Prospect", "Competitor", "Other"]
```

### Contact Status
```python
CONTACT_STATUS = ["Active", "Inactive"]
```

### Lead Status
```python
LEAD_STATUS = ["New", "Contacted", "Qualified", "Unqualified", "Converted"]
```

### Lead Rating
```python
LEAD_RATING = ["Hot", "Warm", "Cold"]
```

### Opportunity Stage
```python
OPPORTUNITY_STAGE = [
    "Prospecting",
    "Qualification",
    "Needs Analysis",
    "Value Proposition",
    "Proposal",
    "Negotiation",
    "Closed Won",
    "Closed Lost"
]
```

### Activity Type
```python
ACTIVITY_TYPE = ["Task", "Call", "Email", "Meeting", "Note"]
```

### Activity Status
```python
ACTIVITY_STATUS = ["Open", "In Progress", "Completed", "Cancelled"]
```

### Activity Priority
```python
ACTIVITY_PRIORITY = ["Low", "Normal", "High"]
```

### Case Status
```python
CASE_STATUS = ["New", "Working", "Escalated", "Closed"]
```

### Case Priority
```python
CASE_PRIORITY = ["Low", "Medium", "High", "Critical"]
```

### Quote Status
```python
QUOTE_STATUS = ["Draft", "Pending", "Accepted", "Rejected", "Expired"]
```

### Campaign Status
```python
CAMPAIGN_STATUS = ["Planned", "Active", "Completed", "Aborted"]
```

### Touchpoint Type
```python
TOUCHPOINT_TYPE = ["Call", "Meeting", "Email", "Demo", "Presentation", "Site Visit"]
```

## Range Validations

| Field | Min | Max | Entity |
|-------|-----|-----|--------|
| probability | 0 | 100 | opportunities |
| amount | 0 | 999999999999.99 | opportunities |
| annual_revenue | 0 | 999999999999.99 | accounts, leads |
| employee_count | 0 | 10000000 | accounts, leads |
| engagement_score | 1 | 10 | touchpoints |
| duration_minutes | 0 | 1440 | activities, touchpoints |

## Required Field Validations

### Account (CREATE)
- `account_name` - Required, non-empty

### Contact (CREATE)
- `first_name` - Required, non-empty
- `last_name` - Required, non-empty

### Lead (CREATE)
- `last_name` - Required, non-empty

### Opportunity (CREATE)
- `opportunity_name` - Required, non-empty
- `stage` - Required, valid enum

### Activity (CREATE)
- `activity_type` - Required, valid enum
- `subject` - Required, non-empty

### Case (CREATE)
- `case_number` - Required, unique
- `subject` - Required, non-empty

### Quote (CREATE)
- `quote_number` - Required, unique
- `quote_name` - Required, non-empty

### Quote Line Item (CREATE)
- `quote_id` - Required, FK to quotes
- `product_id` - Required, FK to products
- `quantity` - Required, must be > 0
- `unit_price` - Required, must be ≥ 0

### Lead Conversion (CONVERT)
- `lead_id` - Required, must exist
- `lead_status` - Must be "Qualified" or "Contacted"
- `is_converted` - Must be false (not already converted)
- `company_name` - Required if create_account=true
- `last_name` - Required (for contact creation)

### Touchpoint (CREATE)
- `touchpoint_type` - Required, valid enum
- `subject` - Required, non-empty
- `touchpoint_date` - Required
- At least one of: `lead_id`, `opportunity_id`, `account_id`, `contact_id`

## Foreign Key Validations

| Entity | Field | References |
|--------|-------|------------|
| accounts | owner_id | users.user_id |
| accounts | parent_account_id | accounts.account_id |
| accounts | created_by | users.user_id |
| accounts | modified_by | users.user_id |
| contacts | account_id | accounts.account_id |
| contacts | owner_id | users.user_id |
| contacts | reports_to_id | contacts.contact_id |
| leads | owner_id | users.user_id |
| leads | converted_account_id | accounts.account_id |
| leads | converted_contact_id | contacts.contact_id |
| leads | converted_opportunity_id | opportunities.opportunity_id |
| opportunities | account_id | accounts.account_id |
| opportunities | primary_contact_id | contacts.contact_id |
| opportunities | owner_id | users.user_id |
| opportunities | campaign_id | campaigns.campaign_id |
| opportunities | competitor_id | accounts.account_id |
| activities | owner_id | users.user_id |
| activities | assigned_to_id | users.user_id |
| touchpoints | lead_id | leads.lead_id |
| touchpoints | opportunity_id | opportunities.opportunity_id |
| touchpoints | account_id | accounts.account_id |
| touchpoints | contact_id | contacts.contact_id |
| touchpoints | owner_id | users.user_id |
| touchpoints | created_by | users.user_id |
| cases | account_id | accounts.account_id |
| cases | contact_id | contacts.contact_id |
| cases | owner_id | users.user_id |
| cases | parent_case_id | cases.case_id |
| quotes | opportunity_id | opportunities.opportunity_id |
| quotes | account_id | accounts.account_id |
| quotes | contact_id | contacts.contact_id |
| quotes | owner_id | users.user_id |
| quote_line_items | quote_id | quotes.quote_id |
| quote_line_items | product_id | products.product_id |
| campaigns | parent_campaign_id | campaigns.campaign_id |
| campaigns | owner_id | users.user_id |

## Stage Transition Rules

### Opportunity Stage Transitions
```python
STAGE_TRANSITIONS = {
    "qualification": ["discovery", "closed_lost"],
    "discovery": ["proposal", "qualification", "closed_lost"],
    "proposal": ["negotiation", "discovery", "closed_lost"],
    "negotiation": ["closed_won", "closed_lost", "proposal"],
    "closed_won": [],  # Terminal state
    "closed_lost": ["qualification"]  # Can reopen
}
```

### Lead Status Transitions
```python
LEAD_STATUS_TRANSITIONS = {
    "New": ["Contacted", "Qualified", "Unqualified"],
    "Contacted": ["Qualified", "Unqualified", "New"],
    "Qualified": ["Converted", "Unqualified", "Contacted"],
    "Unqualified": ["Contacted", "New"],
    "Converted": []  # Terminal state
}

# Conversion allowed from these statuses
LEAD_CONVERSION_ALLOWED = ["Qualified", "Contacted"]
```

### Quote Status Transitions
```python
QUOTE_STATUS_TRANSITIONS = {
    "Draft": ["Pending"],
    "Pending": ["Accepted", "Rejected", "Expired"],
    "Accepted": [],  # Terminal state
    "Rejected": [],  # Can clone to new Draft
    "Expired": []    # Can clone to new Draft
}

# Modification allowed in these statuses
QUOTE_MODIFIABLE = ["Draft"]

# Clone allowed from these statuses
QUOTE_CLONABLE = ["Draft", "Pending", "Accepted", "Rejected", "Expired"]
```

## Lead Conversion Rules

### Pre-Conversion Checks
| Check | Rule | Blocking |
|-------|------|----------|
| Lead exists | lead_id must be valid UUID | ✅ Yes |
| Not converted | is_converted = false | ✅ Yes |
| Status valid | lead_status IN ("Qualified", "Contacted") | ✅ Yes |
| Company name | company_name NOT NULL if create_account=true | ✅ Yes |
| Last name | last_name NOT NULL | ✅ Yes |
| Owner valid | owner_id exists in users table | ✅ Yes |
| Existing account | existing_account_id exists if provided | ✅ Yes |
| Duplicate check | Warn if company_name exists in accounts | ⚠️ Warning |

### Post-Conversion Updates
```python
lead_update = {
    "is_converted": True,
    "converted_account_id": new_account_id,
    "converted_contact_id": new_contact_id,
    "converted_opportunity_id": new_opportunity_id,  # if created
    "converted_date": datetime.now(),
    "lead_status": "Converted"
}
```

## Quote Builder Rules

### Quote Validations
| Check | Rule | Blocking |
|-------|------|----------|
| quote_name | Required, non-empty | ✅ Yes |
| opportunity_id | Must exist in opportunities | ✅ Yes |
| account_id | Must exist in accounts | ✅ Yes |
| contact_id | Must exist in contacts | ✅ Yes |
| owner_id | Must exist in users | ✅ Yes |
| expiration_date | Warn if in past | ⚠️ Warning |
| status | Must be valid enum | ✅ Yes |

### Line Item Validations
| Check | Rule | Blocking |
|-------|------|----------|
| product_id | Must exist in products | ✅ Yes |
| product active | product.is_active = true | ✅ Yes |
| quantity | Must be > 0 | ✅ Yes |
| unit_price | Must be ≥ 0 | ✅ Yes |
| discount_percent | Must be ≥ 0 and ≤ 100 | ✅ Yes |

### Pricing Calculation Rules
```python
# Line item total
total_price = quantity * unit_price * (1 - discount_percent / 100)

# Quote totals
subtotal = sum(total_prices)
total = subtotal - quote_discount + tax + shipping
```

## Cascade Rules

### Soft-Delete Cascade Checks
When deactivating an **account**, check for:
- Active contacts (warn, don't block)
- Open opportunities (block unless confirmed)

### Hard-Delete Prevention
- Never allow hard deletes via API
- All deletes are soft-deletes (status → inactive)

## Validation Response Format

```python
class ValidationResult:
    is_valid: bool
    errors: list[str]  # List of validation error messages
    warnings: list[str]  # Non-blocking warnings
    field_errors: dict[str, str]  # Field-specific errors

# Example
{
    "is_valid": False,
    "errors": ["Invalid stage value: 'unknown'"],
    "warnings": ["Amount is unusually high (>$1M)"],
    "field_errors": {
        "stage": "Must be one of: qualification, discovery, proposal, negotiation, closed_won, closed_lost"
    }
}
```

## Pre-flight Checklist

Before executing any write:

1. ✅ Schema validation (field types)
2. ✅ Required field check
3. ✅ Enum validation
4. ✅ Range validation
5. ✅ FK existence check
6. ✅ Stage transition check (if applicable)
7. ✅ Cascade impact check
8. ✅ User confirmation received
9. ✅ Dry-run preview shown
