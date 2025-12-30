# Lightning CRM Operations Skill

## Metadata
```yaml
id: lightning-crm-ops
version: 1.0.0
agent: Microsoft Agent Lightning
type: mutation
```

## Agent Reference
- **Repository:** https://github.com/microsoft/agent-lightning
- **Documentation:** https://microsoft.github.io/agent-lightning/
- **Installation:** `pip install agentlightning`
- **arXiv Paper:** https://arxiv.org/abs/2508.03680

## Agent Lightning Integration

### Core Concepts
Agent Lightning provides zero-code-change optimization for AI agents through:
- **LightningStore:** Central hub for tasks, resources, and traces
- **Emit helpers:** `agl.emit_action()`, `agl.emit_reward()` for RL training
- **Tracer:** Automatic collection of prompts, tool calls, and rewards

### Training Integration
```python
import agentlightning as agl

# Emit action for training
agl.emit_action(
    action_type="update",
    entity="opportunity", 
    payload={"stage": "negotiation"}
)

# Emit reward signal
agl.emit_reward(
    success=True,
    affected_rows=1,
    validation_passed=True
)
```

### Supported Algorithms
- Reinforcement Learning (RL)
- Automatic Prompt Optimization
- Supervised Fine-tuning

## Mission
Perform validated CRM mutations (create, update, delete) via Microsoft Agent Lightning. This skill ensures safe writes with dry-run previews, validation checks, and user confirmation.

## Inputs

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| action | string | ✅ | Action type: create, update, delete, bulk_update |
| entity | string | ✅ | Target entity: account, contact, opportunity, activity |
| target_id | string | ❌ | Entity ID (required for update/delete) |
| target_ids | list[string] | ❌ | Entity IDs (for bulk operations) |
| changes | object | ✅ | Field changes to apply |
| dry_run | boolean | ❌ | Preview only, no commit (default: true) |
| user_confirmed | boolean | ❌ | User has confirmed the action |
| invariants | list[string] | ❌ | Additional validation rules to check |

### Example Input
```json
{
  "action": "update",
  "entity": "opportunity",
  "target_id": "opp-456",
  "changes": {
    "stage": "negotiation",
    "probability": 60
  },
  "dry_run": true,
  "user_confirmed": false
}
```

## Outputs

| Field | Type | Description |
|-------|------|-------------|
| status | string | success, error, preview, awaiting_confirmation |
| affected_ids | list[string] | IDs of affected records |
| rows_affected | int | Number of rows modified |
| changes_applied | object | Before/after values |
| validation_report | object | Validation check results |
| error | object | Error details if failed |

### Example Output (Preview)
```json
{
  "status": "preview",
  "affected_ids": ["opp-456"],
  "would_affect": {
    "current": { "stage": "proposal", "probability": 40 },
    "proposed": { "stage": "negotiation", "probability": 60 }
  },
  "validation_report": {
    "enum_checks": { "stage": "passed" },
    "range_checks": { "probability": "passed" },
    "transition_check": "passed"
  },
  "awaiting_confirmation": true
}
```

### Example Output (Success)
```json
{
  "status": "success",
  "affected_ids": ["opp-456"],
  "rows_affected": 1,
  "changes_applied": {
    "stage": { "old": "proposal", "new": "negotiation" },
    "probability": { "old": 40, "new": 60 }
  },
  "executed_at": "2025-12-30T10:30:00Z"
}
```

## Workflow

```
1. Validate action type and entity
2. Check read-only mode → block if enabled
3. Validate target_id(s) exist
4. Run validation checks:
   - FK references
   - Enum values
   - Range constraints
   - Stage transitions
5. If dry_run=true → return preview
6. If user_confirmed=false → request confirmation
7. Execute mutation in transaction
8. On success → return result with affected IDs
9. On failure → rollback, return error details
10. Log full operation for audit
```

## Guardrails

- ✅ Always show dry-run preview before execution
- ✅ Require explicit user confirmation for writes
- ✅ Validate all FK references before write
- ✅ Enforce enum and range constraints
- ✅ Check stage transition validity
- ✅ Limit bulk operations (max 50 rows default)
- ✅ Use transactions for atomicity
- ❌ Block if read-only mode enabled
- ❌ No hard deletes (soft-delete only)

## Dependencies

- `scripts/run_lightning_action.py` — Execution logic
- `scripts/validate_change.py` — Validation engine
- `references/lightning-payloads.md` — Payload templates
- `references/validation-checks.md` — Validation rules
- `references/circuit-breakers.md` — Circuit breaker config

## Error Handling

| Error | Response |
|-------|----------|
| FK_VIOLATION | "Referenced {field} does not exist" |
| INVALID_ENUM | "Invalid value for {field}. Allowed: {values}" |
| INVALID_TRANSITION | "Cannot transition from {old} to {new}" |
| RANGE_VIOLATION | "{field} must be between {min} and {max}" |
| READ_ONLY_MODE | "System is in read-only mode. Writes disabled." |
| CIRCUIT_OPEN | "Write operations temporarily unavailable" |

## Confirmation Flow

```
User: "Update the deal stage to negotiation"
           ↓
[Validation passes]
           ↓
Agent: "I'll update opportunity 'Enterprise Deal' (opp-456):
        - Stage: proposal → negotiation
        - Probability: 40 → 60
        
        This will affect 1 record. Confirm? (yes/no)"
           ↓
User: "yes"
           ↓
[Execute and return success]
```
