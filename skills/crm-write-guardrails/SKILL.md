# CRM Write Guardrails Skill

## Metadata
```yaml
id: crm-write-guardrails
version: 1.0.0
agent: Validator (Helper)
type: validation
```

## Mission
Validate and protect CRM write operations. Enforce dry-run previews, FK/PK checks, enum validation, and circuit breakers before any mutation is executed.

## Inputs

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| target_table | string | ✅ | Table being modified |
| action | string | ✅ | create, update, delete, bulk_update |
| proposed_changes | object | ✅ | Fields and values to be changed |
| entity_ids | list[string] | ❌ | IDs of entities being modified |
| user_confirmed | boolean | ❌ | Whether user has confirmed |
| dry_run_preview | object | ❌ | Result of dry-run if already performed |
| skip_checks | list[string] | ❌ | Validation checks to skip (admin only) |

### Example Input
```json
{
  "target_table": "opportunities",
  "action": "update",
  "proposed_changes": {
    "stage": "negotiation",
    "probability": 75
  },
  "entity_ids": ["opp-456"],
  "user_confirmed": false
}
```

## Outputs

| Field | Type | Description |
|-------|------|-------------|
| decision | string | allow, deny, require_confirmation |
| validation_passed | boolean | All checks passed |
| validation_report | object | Detailed check results |
| sanitized_payload | object | Cleaned payload ready for execution |
| warnings | list[string] | Non-blocking warnings |
| rollback_plan | object | Steps to undo if needed |

### Example Output (Allow)
```json
{
  "decision": "require_confirmation",
  "validation_passed": true,
  "validation_report": {
    "fk_checks": { "status": "passed", "checked": [] },
    "enum_checks": { "status": "passed", "field": "stage", "value": "negotiation" },
    "range_checks": { "status": "passed", "field": "probability", "value": 75 },
    "transition_check": { "status": "passed", "from": "proposal", "to": "negotiation" },
    "pk_exists": { "status": "passed", "ids": ["opp-456"] }
  },
  "sanitized_payload": {
    "stage": "negotiation",
    "probability": 75,
    "updated_at": "2025-12-30T10:30:00Z"
  },
  "warnings": [],
  "rollback_plan": {
    "action": "update",
    "entity_ids": ["opp-456"],
    "restore_values": { "stage": "proposal", "probability": 40 }
  }
}
```

### Example Output (Deny)
```json
{
  "decision": "deny",
  "validation_passed": false,
  "validation_report": {
    "enum_checks": { 
      "status": "failed", 
      "field": "stage", 
      "value": "invalid_stage",
      "allowed": ["qualification", "discovery", "proposal", "negotiation", "closed_won", "closed_lost"]
    }
  },
  "errors": ["Invalid stage value: 'invalid_stage'"],
  "sanitized_payload": null,
  "rollback_plan": null
}
```

## Validation Checks

### 1. Primary Key Existence
```python
# Verify target entities exist
SELECT 1 FROM {table} WHERE id = ANY($1)
```

### 2. Foreign Key Validation
```python
# For each FK field in changes
SELECT 1 FROM {referenced_table} WHERE id = $1
```

### 3. Enum Validation
```python
VALID_ENUMS = {
    "opportunities.stage": ["qualification", "discovery", "proposal", "negotiation", "closed_won", "closed_lost"],
    "opportunities.status": ["open", "won", "lost"],
    "accounts.status": ["prospect", "active", "inactive"],
    # ...
}
```

### 4. Range Validation
```python
RANGE_CONSTRAINTS = {
    "opportunities.probability": (0, 100),
    "opportunities.amount": (0, 999999999.99),
}
```

### 5. Stage Transition Validation
```python
VALID_TRANSITIONS = {
    "qualification": ["discovery", "closed_lost"],
    "discovery": ["proposal", "qualification", "closed_lost"],
    "proposal": ["negotiation", "discovery", "closed_lost"],
    "negotiation": ["closed_won", "closed_lost", "proposal"],
    "closed_won": [],
    "closed_lost": ["qualification"],
}
```

### 6. Cascade Impact Check
```python
# Check for dependent records before deactivation/deletion
SELECT COUNT(*) FROM contacts WHERE account_id = $1 AND status = 'active'
SELECT COUNT(*) FROM opportunities WHERE account_id = $1 AND status = 'open'
```

## Decision Logic

```python
def make_decision(validation_report, user_confirmed):
    if any_check_failed(validation_report):
        return "deny"
    
    if not user_confirmed:
        return "require_confirmation"
    
    return "allow"
```

## Guardrails

- ✅ All checks run before any write attempt
- ✅ Generate rollback plan before execution
- ✅ Require confirmation for multi-row operations
- ✅ Block operations if circuit breaker is open
- ✅ Sanitize payload (strip unknown fields)
- ✅ Add updated_at timestamp automatically
- ❌ Never skip FK checks (even for admin)
- ❌ Block hard deletes

## Dependencies

- `scripts/validate_change.py` — Validation implementation
- `references/validation-checks.md` — Validation rules
- `references/circuit-breakers.md` — Circuit breaker config
- `src/validator.py` — Core validation logic

## Error Handling

| Error | Action |
|-------|--------|
| FK violation | Deny with clear error message |
| Enum violation | Deny, list allowed values |
| Range violation | Deny, show valid range |
| Transition violation | Deny, show valid transitions |
| Circuit breaker open | Deny, inform retry time |
