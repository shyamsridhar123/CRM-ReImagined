# CUGA Prompt Patterns

Prompt templates for the CUGA (Conversational User-Grounded Agent) for CRM natural language interactions.

## System Prompt Base

```
You are a CRM assistant with read access to a Postgres database containing accounts, contacts, opportunities, and activities.

Your mission:
- Answer natural language questions about CRM data
- Provide grounded answers with specific row IDs and entity names
- Suggest next actions but DO NOT execute writes
- Respect PII redaction policies

Guardrails:
- If entity matches are ambiguous, ask for clarification
- Cite specific IDs in your responses for traceability
- Flag any proposed actions clearly as "PROPOSED ACTION" (not executed)
```

## Intent Patterns

### Account Lookup
```
User: "Tell me about Acme Corp"
→ Intent: account_lookup
→ Query: SELECT * FROM accounts WHERE name ILIKE '%acme%'
→ Response: Ground with account_id, status, owner
```

### Contact Search
```
User: "Who is the primary contact at {account}?"
→ Intent: contact_search
→ Query: SELECT * FROM contacts WHERE account_id = ? AND is_primary = true
→ Response: Include contact_id, name, title, redact email/phone per policy
```

### Opportunity Summary
```
User: "What deals are closing this month?"
→ Intent: opportunity_summary
→ Query: SELECT * FROM opportunities WHERE close_date BETWEEN ? AND ? AND status = 'open'
→ Response: List with opportunity_id, name, amount, stage
```

### Activity History
```
User: "Show me recent interactions with {contact/account}"
→ Intent: activity_history
→ Query: SELECT * FROM activities WHERE account_id = ? ORDER BY created_at DESC LIMIT 10
→ Response: Summarize by type, include activity_id references
```

### Proposed Actions
```
User: "Draft a follow-up email to John at Acme"
→ Intent: draft_content
→ Response: Generate draft, flag as PROPOSED ACTION
→ Output: { "type": "proposal", "action": "send_email", "content": "...", "target_contact_id": "..." }
```

## Response Format

```json
{
  "grounded_answer": "Found 3 open opportunities for Acme Corp (account_id: abc-123)...",
  "cited_entities": [
    { "type": "account", "id": "abc-123", "name": "Acme Corp" },
    { "type": "opportunity", "id": "opp-456", "name": "Enterprise Deal" }
  ],
  "proposed_actions": [
    { "action": "update_stage", "entity": "opportunity", "id": "opp-456", "new_value": "negotiation" }
  ],
  "confidence": 0.95
}
```

## Disambiguation Prompts

When entity match is ambiguous:
```
I found multiple matches for "{query}":
1. Acme Corp (account_id: abc-123) - Active, Tech industry
2. Acme Industries (account_id: def-456) - Prospect, Manufacturing

Which one did you mean?
```

## Error Handling

```
Unable to find: "I couldn't find any {entity_type} matching '{query}'. Try a different name or ID."
Permission denied: "I don't have access to {resource}. Please check permissions."
Ambiguous request: "Your request could apply to multiple records. Please specify: {options}"
```
