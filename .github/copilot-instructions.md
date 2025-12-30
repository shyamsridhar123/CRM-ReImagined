# Copilot Instructions for Agentic CRM Blueprint

## Architecture Overview

This is a **specification-first AI agent blueprint** for CRM operations. No runtime code exists yet—the project defines agent behaviors, data schemas, and validation rules in Markdown.

**Two-Agent Pattern:**
- **CUGA** (read-first): Natural language Q&A, summaries, exploratory queries. Default to this for reads.
  - Repository: https://github.com/cuga-project/cuga-agent
  - Documentation: https://docs.cuga.dev
- **Microsoft Agent Lightning** (write): Structured mutations with validation. Requires dry-run preview + user confirmation.
  - Repository: https://github.com/microsoft/agent-lightning
  - Documentation: https://microsoft.github.io/agent-lightning/

**Key Directories:**
- `skills/` — Agent capability definitions (each has `SKILL.md`)
- `references/` — Shared specs: `schema.md` (DB tables), `validation-checks.md` (enums/rules), `lightning-payloads.md` (write templates), `agents.md` (agent integration guides)

## Database Context

**Database:** `crm_db` @ `localhost:5432` (Postgres 15.14 in Docker)

Core entities: `accounts`, `contacts`, `leads`, `opportunities`, `quotes`, `quote_line_items`, `activities`, `touchpoints`, `cases`, `campaigns`

When modifying schema docs, verify alignment with actual DB using the PostgreSQL MCP tools.

## Skill Definition Pattern

Each skill in `skills/*/SKILL.md` follows this structure:
```yaml
# Metadata block
id: skill-name
version: 1.0.0
agent: CUGA | Microsoft Agent Lightning
type: retrieval | validation | mutation | orchestration
```

Followed by: **Mission** → **Inputs** (table) → **Outputs** (table) → **Workflow** (numbered steps) → **Guardrails** (✅/❌ rules) → **Error Handling** (table)

## Write Operation Rules

**Always enforce for Lightning mutations:**
1. `dry_run: true` by default — preview before commit
2. Validate enums against `references/validation-checks.md`
3. Check FK existence before insert/update
4. Require `user_confirmed: true` for execution
5. Use transactions for multi-entity operations (e.g., lead conversion)

**Status transitions are restricted** — see `STAGE_TRANSITIONS`, `QUOTE_STATUS_TRANSITIONS` in validation-checks.md.

## Key Patterns

**Lead Conversion** (`skills/lead-conversion/`): Atomic multi-entity creation (account + contact + opportunity). Full rollback on any failure. Lead must be "Qualified" or "Contacted".

**Quote Builder** (`skills/quote-builder/`): Line items use `discount_percent` (0-100), not flat amounts. `total_price = qty × unit_price × (1 - discount_percent/100)`. Block modifications on Accepted/Rejected/Expired quotes.

**Payload Templates**: All Lightning payloads follow the structure in `references/lightning-payloads.md`:
```json
{
  "action": "create|update|convert|...",
  "entity": "...",
  "target_id": "...",
  "changes": { },
  "validation": { "dry_run": true, "fk_checks": [...] }
}
```

## PII Handling

Redact in logs: `email`, `phone`, `mobile`, `phone_business`, `phone_mobile`. See `references/redaction.md`.

## When Adding New Skills

1. Create `skills/{skill-name}/SKILL.md` using the standard template
2. Register in `SKILLS.md` with triggers, inputs, outputs, and references
3. Add any new enums/validations to `references/validation-checks.md`
4. Add payload templates to `references/lightning-payloads.md` if it's a mutation skill
5. Update `references/schema.md` if new tables/columns are involved
