````markdown
# Lead Conversion Skill

## Metadata
```yaml
id: lead-conversion
version: 1.0.0
agent: Microsoft Agent Lightning
type: mutation
parent_skill: lightning-crm-ops
```

## Mission
Convert qualified leads into accounts, contacts, and opportunities in a single atomic transaction. This sub-agent handles the complex multi-entity creation workflow with field mapping, validation, and rollback on failure.

## Inputs

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| lead_id | string | ✅ | UUID of the lead to convert |
| create_account | boolean | ✅ | Create new account from lead |
| create_contact | boolean | ✅ | Create new contact from lead |
| create_opportunity | boolean | ❌ | Create opportunity (default: true) |
| existing_account_id | string | ❌ | Use existing account instead of creating |
| opportunity_name | string | ❌ | Name for the opportunity (default: lead company + " - Opportunity") |
| opportunity_amount | number | ❌ | Initial deal amount |
| opportunity_stage | string | ❌ | Initial stage (default: "Qualification") |
| opportunity_close_date | string | ❌ | Expected close date (ISO 8601) |
| owner_id | string | ❌ | Owner for created entities (default: lead owner) |
| dry_run | boolean | ❌ | Preview only, no commit (default: true) |
| user_confirmed | boolean | ❌ | User has confirmed the conversion |

### Example Input
```json
{
  "lead_id": "lead-789",
  "create_account": true,
  "create_contact": true,
  "create_opportunity": true,
  "opportunity_name": "Acme Corp Enterprise Deal",
  "opportunity_amount": 75000.00,
  "opportunity_stage": "Qualification",
  "opportunity_close_date": "2025-06-30",
  "dry_run": true,
  "user_confirmed": false
}
```

## Outputs

| Field | Type | Description |
|-------|------|-------------|
| status | string | success, error, preview, awaiting_confirmation |
| lead_id | string | Original lead ID |
| account_id | string | Created/linked account ID |
| contact_id | string | Created contact ID |
| opportunity_id | string | Created opportunity ID (if requested) |
| field_mappings | object | How lead fields were mapped to new entities |
| validation_report | object | Validation check results |
| error | object | Error details if failed |
| rollback_performed | boolean | Whether rollback was executed on failure |

### Example Output (Preview)
```json
{
  "status": "preview",
  "lead_id": "lead-789",
  "would_create": {
    "account": {
      "account_name": "Acme Corp",
      "industry": "Technology",
      "annual_revenue": 5000000,
      "phone": "+1-555-123-4567"
    },
    "contact": {
      "first_name": "John",
      "last_name": "Smith",
      "email": "john.smith@acme.com",
      "title": "VP Engineering",
      "account_id": "[new_account]"
    },
    "opportunity": {
      "opportunity_name": "Acme Corp Enterprise Deal",
      "amount": 75000.00,
      "stage": "Qualification",
      "close_date": "2025-06-30",
      "account_id": "[new_account]",
      "primary_contact_id": "[new_contact]"
    }
  },
  "field_mappings": {
    "lead.company_name": "account.account_name",
    "lead.first_name": "contact.first_name",
    "lead.last_name": "contact.last_name",
    "lead.email": "contact.email",
    "lead.phone": "contact.phone_business",
    "lead.title": "contact.title",
    "lead.industry": "account.industry",
    "lead.annual_revenue": "account.annual_revenue",
    "lead.lead_source": "opportunity.lead_source"
  },
  "validation_report": {
    "lead_status_check": "passed (Qualified)",
    "not_already_converted": "passed",
    "required_fields": "passed",
    "owner_exists": "passed"
  },
  "awaiting_confirmation": true
}
```

### Example Output (Success)
```json
{
  "status": "success",
  "lead_id": "lead-789",
  "account_id": "acc-new-123",
  "contact_id": "con-new-456",
  "opportunity_id": "opp-new-789",
  "lead_updated": {
    "is_converted": true,
    "converted_account_id": "acc-new-123",
    "converted_contact_id": "con-new-456",
    "converted_opportunity_id": "opp-new-789",
    "converted_date": "2025-12-30T14:00:00Z",
    "lead_status": "Converted"
  },
  "executed_at": "2025-12-30T14:00:00Z",
  "transaction_id": "txn-abc-123"
}
```

## Field Mapping Rules

| Lead Field | Maps To | Notes |
|------------|---------|-------|
| company_name | account.account_name | Required for account creation |
| first_name | contact.first_name | |
| last_name | contact.last_name | Required |
| email | contact.email | PII - redact in logs |
| phone | contact.phone_business | PII - redact in logs |
| mobile | contact.phone_mobile | PII - redact in logs |
| title | contact.title | |
| street | account.billing_street, contact.mailing_street | Copied to both |
| city | account.billing_city, contact.mailing_city | |
| state | account.billing_state, contact.mailing_state | |
| postal_code | account.billing_postal_code, contact.mailing_postal_code | |
| country | account.billing_country, contact.mailing_country | |
| industry | account.industry | |
| annual_revenue | account.annual_revenue | |
| employee_count | account.employee_count | |
| website | account.website | |
| lead_source | account.lead_source, contact.lead_source, opportunity.lead_source | |
| owner_id | account.owner_id, contact.owner_id, opportunity.owner_id | Inherited |
| description | account.description | |

## Workflow

```
1. Validate lead_id exists
2. Fetch lead record
3. Check lead status is convertible:
   - Must be "Qualified" (or "Contacted" with override)
   - Must NOT already be converted (is_converted = false)
4. Validate owner_id if provided (else use lead.owner_id)
5. If existing_account_id provided:
   - Validate account exists
   - Skip account creation
6. Build field mappings for new entities
7. Validate required fields:
   - Account: company_name (if creating)
   - Contact: last_name
   - Opportunity: opportunity_name (generated if not provided)
8. If dry_run=true → return preview with field mappings
9. If user_confirmed=false → request confirmation
10. BEGIN TRANSACTION
    a. Create account (if create_account=true)
    b. Create contact with account_id FK
    c. Create opportunity (if create_opportunity=true) with account_id + contact_id
    d. Update lead:
       - is_converted = true
       - converted_account_id = account.account_id
       - converted_contact_id = contact.contact_id
       - converted_opportunity_id = opportunity.opportunity_id
       - converted_date = now()
       - lead_status = "Converted"
11. COMMIT TRANSACTION
12. On any failure → ROLLBACK, return error
13. Log conversion for audit (redact PII)
14. Return success with all created IDs
```

## Guardrails

- ✅ Require lead status = "Qualified" (soft override for "Contacted")
- ✅ Block if lead already converted
- ✅ Validate company_name exists for account creation
- ✅ Always show dry-run preview before execution
- ✅ Require explicit user confirmation
- ✅ Use single transaction for atomicity
- ✅ Rollback all entities on any failure
- ✅ Inherit owner from lead if not specified
- ✅ Redact PII (email, phone) in logs
- ❌ Do NOT convert leads with status "Unqualified" or "New" without explicit override
- ❌ Do NOT allow partial conversion (all-or-nothing)
- ❌ Do NOT create duplicate accounts (warn if company_name exists)

## Pre-Conversion Checks

| Check | Rule | Blocking |
|-------|------|----------|
| Lead exists | lead_id must be valid UUID in leads table | ✅ Yes |
| Not converted | is_converted = false | ✅ Yes |
| Status valid | lead_status IN ("Qualified", "Contacted") | ✅ Yes (soft for Contacted) |
| Company name | company_name NOT NULL if create_account=true | ✅ Yes |
| Last name | last_name NOT NULL | ✅ Yes |
| Owner valid | owner_id exists in users table | ✅ Yes |
| Existing account | existing_account_id exists if provided | ✅ Yes |
| Duplicate check | Warn if company_name already exists in accounts | ⚠️ Warning |

## Dependencies

- `scripts/convert_lead.py` — Conversion execution logic
- `scripts/validate_change.py` — Validation engine
- `references/lightning-payloads.md` — Payload templates
- `references/validation-checks.md` — Validation rules
- `references/schema.md` — Entity schemas
- `references/redaction.md` — PII redaction rules

## Error Handling

| Error | Response | Rollback |
|-------|----------|----------|
| LEAD_NOT_FOUND | "Lead with ID {lead_id} does not exist" | N/A |
| ALREADY_CONVERTED | "Lead has already been converted on {date}" | N/A |
| INVALID_STATUS | "Lead status must be Qualified or Contacted, got: {status}" | N/A |
| MISSING_COMPANY | "Company name is required to create an account" | N/A |
| MISSING_LAST_NAME | "Last name is required to create a contact" | N/A |
| INVALID_OWNER | "Owner ID {owner_id} does not exist" | N/A |
| ACCOUNT_NOT_FOUND | "Existing account {id} not found" | N/A |
| ACCOUNT_CREATE_FAILED | "Failed to create account: {reason}" | ✅ Full |
| CONTACT_CREATE_FAILED | "Failed to create contact: {reason}" | ✅ Full |
| OPPORTUNITY_CREATE_FAILED | "Failed to create opportunity: {reason}" | ✅ Full |
| LEAD_UPDATE_FAILED | "Failed to update lead conversion status: {reason}" | ✅ Full |
| TRANSACTION_FAILED | "Conversion transaction failed, all changes rolled back" | ✅ Full |

## Confirmation Flow

```
User: "Convert the Acme Corp lead to an opportunity"
           ↓
[Fetch lead, validate status]
           ↓
Agent: "I'll convert lead 'John Smith - Acme Corp' (lead-789):
        
        ✅ Create Account: Acme Corp
        ✅ Create Contact: John Smith (john.smith@acme.com)
        ✅ Create Opportunity: Acme Corp - Opportunity ($75,000)
        
        Lead status will change: Qualified → Converted
        
        Confirm conversion? (yes/no)"
           ↓
User: "yes"
           ↓
[Execute atomic conversion]
           ↓
Agent: "✅ Lead converted successfully!
        - Account: Acme Corp (acc-new-123)
        - Contact: John Smith (con-new-456)
        - Opportunity: Acme Corp - Opportunity (opp-new-789)"
```

## Rollback Scenario

```
BEGIN TRANSACTION
  ✅ Account created: acc-new-123
  ✅ Contact created: con-new-456
  ❌ Opportunity creation failed: "stage 'Invalid' not allowed"
  
ROLLBACK TRANSACTION
  ↺ Contact con-new-456 deleted
  ↺ Account acc-new-123 deleted
  
Response: {
  "status": "error",
  "error_code": "OPPORTUNITY_CREATE_FAILED",
  "message": "Failed to create opportunity: Invalid stage value",
  "rollback_performed": true,
  "entities_rolled_back": ["acc-new-123", "con-new-456"]
}
```

````
