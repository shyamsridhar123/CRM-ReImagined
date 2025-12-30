# CUGA CRM Orchestration Skill

## Metadata
```yaml
id: cuga-crm-orchestration
version: 1.0.0
agent: CUGA
type: orchestration
```

## Agent Reference
- **Repository:** https://github.com/cuga-project/cuga-agent
- **Documentation:** https://docs.cuga.dev
- **Installation:** `git clone https://github.com/cuga-project/cuga-agent.git && cd cuga-agent && uv sync`

## CUGA Configuration for CRM

### Reasoning Mode Selection
| Mode | Use Case | Configuration |
|------|----------|---------------|
| `fast` | Simple lookups: "What's account X's status?" | `cuga_mode = "fast"` |
| `balanced` | Complex queries: "Top opportunities by stage" | `cuga_mode = "balanced"` |
| `accurate` | Deep analysis: "Revenue forecast by territory" | `cuga_mode = "accurate"` |

### Task Mode
Set `mode = 'api'` in `settings.toml` for CRM API-only operations (no browser).

### Human-in-the-Loop
Enable `api_planner_hitl = true` for approval gates on critical decisions.

## Mission
Route CRM intents to CUGA for natural language Q&A, summarization, and proposed actions. This skill handles read-first flows and generates grounded answers with entity citations.

## Inputs

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| user_intent | string | ✅ | Natural language query from user |
| entity_hints | object | ❌ | Hints for entity resolution (name, id, time range) |
| allowed_tables | list[string] | ❌ | Tables the query can access (default: all) |
| allowed_columns | list[string] | ❌ | Columns to include in response |
| read_only | boolean | ❌ | Force read-only mode (default: true) |
| redaction_policy | string | ❌ | PII redaction level (default: "medium") |

### Example Input
```json
{
  "user_intent": "Tell me about the opportunities closing this month for Acme Corp",
  "entity_hints": {
    "account_name": "Acme Corp",
    "time_range": "current_month"
  },
  "allowed_tables": ["accounts", "opportunities"],
  "read_only": true
}
```

## Outputs

| Field | Type | Description |
|-------|------|-------------|
| grounded_answer | string | NL response with citations |
| cited_entities | list[object] | Entities referenced (type, id, name) |
| proposed_actions | list[object] | Suggested actions (not executed) |
| confidence | float | Confidence score (0-1) |
| sql_executed | string | SQL query that was run (for audit) |

### Example Output
```json
{
  "grounded_answer": "Acme Corp (account_id: abc-123) has 2 opportunities closing this month: Enterprise Deal ($50K, negotiation) and Support Renewal ($12K, proposal).",
  "cited_entities": [
    { "type": "account", "id": "abc-123", "name": "Acme Corp" },
    { "type": "opportunity", "id": "opp-456", "name": "Enterprise Deal" },
    { "type": "opportunity", "id": "opp-789", "name": "Support Renewal" }
  ],
  "proposed_actions": [],
  "confidence": 0.95,
  "sql_executed": "SELECT * FROM opportunities WHERE account_id = 'abc-123' AND close_date BETWEEN '2025-12-01' AND '2025-12-31'"
}
```

## Workflow

```
1. Parse user_intent → extract intent type and entities
2. Resolve entity hints → validate against DB
3. If ambiguous → return disambiguation request
4. Build SQL query → apply filters, limits, allowed columns
5. Execute query (read-only)
6. Apply redaction policy to results
7. Generate grounded NL response with citations
8. If action implied → add to proposed_actions (not executed)
9. Return structured response
```

## Guardrails

- ❌ Never execute writes (INSERT, UPDATE, DELETE)
- ✅ Always cite entity IDs in responses
- ✅ Apply PII redaction before returning
- ✅ Request disambiguation if multiple matches
- ✅ Enforce query limits (max 100 rows default)
- ✅ Log all queries for audit trail

## Dependencies

- `scripts/fetch_context.py` — Query builder
- `scripts/build_cuga_payload.py` — Payload construction
- `references/cuga-prompts.md` — Prompt templates
- `references/schema.md` — Table definitions
- `references/redaction.md` — PII policies

## Error Handling

| Error | Response |
|-------|----------|
| No matches found | "I couldn't find any {entity_type} matching '{query}'." |
| Ambiguous match | Disambiguation prompt with options |
| DB timeout | Retry with backoff, then graceful error |
| Rate limit | Queue request, inform user of delay |
