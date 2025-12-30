# Skills Catalogue (CRM PoC)

Each skill should have its own `SKILL.md` with YAML frontmatter (`name`, `description`) plus concise instructions. Keep long specs in `references/` and scripts in `scripts/`.

## Agent Dependencies

### CUGA (Configurable Universal Generalist Agent)
- **Repository:** https://github.com/cuga-project/cuga-agent
- **Documentation:** https://docs.cuga.dev
- **Installation:** `git clone https://github.com/cuga-project/cuga-agent.git && cd cuga-agent && uv sync`
- **Skills using CUGA:** cuga-crm-orchestration, crm-context-retrieval

### Microsoft Agent Lightning
- **Repository:** https://github.com/microsoft/agent-lightning
- **Documentation:** https://microsoft.github.io/agent-lightning/
- **Installation:** `pip install agentlightning`
- **Skills using Lightning:** lightning-crm-ops, lead-conversion, quote-builder, crm-write-guardrails

See `references/agents.md` for detailed integration guides.

---

## cuga-crm-orchestration
- Frontmatter example:
  ```
  name: cuga-crm-orchestration
  description: Route CRM intents to CUGA for NL Q&A, summaries, and proposed actions; use when the task is read-heavy or requires conversational grounding.
  ```
- Triggers: questions about accounts/contacts/opportunities/activities; ask for summaries, next steps, or draft updates.
- Inputs: user intent + constraints; entity hints (name/id/time window); allowed tables/columns; read-only flag.
- Outputs: grounded answer with cited rows/ids; suggested actions (flagged as proposals).
- Steps: normalize intent → fetch scoped context via retriever → ask CUGA with grounding → return answer with ids and confidence; if action requested, hand off to Lightning skill with a dry-run preview.
- References/scripts: `references/cuga-prompts.md` (prompt patterns), `scripts/build_cuga_payload.py` (payload template), `references/schema.md` (table map).

## lightning-crm-ops
- Frontmatter example:
  ```
  name: lightning-crm-ops
  description: Perform validated CRM mutations via Microsoft Agent Lightning; use for structured updates/inserts, bulk changes, and workflow triggers once entities are confirmed.
  ```
- Triggers: explicit write requests (create/update), status changes, assignments, bulk edits.
- Inputs: validated entity ids, field changes, invariants checklist, dry-run result (if supported), user confirmation.
- Outputs: commit result (rows/ids changed), rollback/failure reason, follow-up reads for verification.
- Steps: validate schema + enums → select-before-update (dry-run) → build Lightning payload → execute with retries → verify via select → log audit entry.
- References/scripts: `references/lightning-payloads.md` (templates), `scripts/run_lightning_action.py` (executor), `references/validation-checks.md` (enum/status rules).

## lead-conversion
- Frontmatter example:
  ```
  name: lead-conversion
  description: Convert qualified leads into accounts, contacts, and opportunities in a single atomic transaction; sub-agent of lightning-crm-ops for complex multi-entity creation.
  ```
- Triggers: lead conversion requests, lead status change to "Converted", explicit "convert this lead" commands.
- Inputs: lead_id, create_account flag, create_contact flag, create_opportunity flag, optional existing_account_id, opportunity details.
- Outputs: created entity IDs (account_id, contact_id, opportunity_id), field mappings applied, rollback status on failure.
- Steps: validate lead status (Qualified/Contacted) → check not already converted → build field mappings → dry-run preview → atomic transaction (create account → contact → opportunity → update lead) → rollback on failure → log audit.
- Guardrails: require user confirmation, full rollback on any failure, redact PII in logs, warn on duplicate company names.
- References/scripts: `skills/lead-conversion/SKILL.md`, `references/lightning-payloads.md`, `references/validation-checks.md`, `references/schema.md`.

## quote-builder
- Frontmatter example:
  ```
  name: quote-builder
  description: Create, update, and manage sales quotes with line items, pricing calculations, and status transitions; sub-agent of lightning-crm-ops for quote lifecycle management.
  ```
- Triggers: quote creation requests, add/update/remove line items, quote status changes (submit, accept, reject, expire), clone quote.
- Inputs: action type, quote_id (for updates), line_items array, pricing fields (discount, tax, shipping), status transitions.
- Outputs: quote_id, quote_number, line items with computed totals, pricing summary, status change confirmation.
- Steps: validate FKs and product availability → check quote status allows modification → build line items with product snapshots → auto-calculate pricing → dry-run preview → execute in transaction → sync to opportunity on accept.
- Guardrails: block changes on Accepted/Rejected/Expired quotes, validate products are active, require quantity > 0, warn on past expiration dates.
- References/scripts: `skills/quote-builder/SKILL.md`, `references/lightning-payloads.md`, `references/validation-checks.md`, `references/schema.md`.

## crm-context-retrieval
- Frontmatter example:
  ```
  name: crm-context-retrieval
  description: Retrieve scoped CRM context from Postgres for agent reasoning; enforce LIMIT/pagination and PII redaction.
  ```
- Triggers: any agent task needing grounded data from Postgres.
- Inputs: entity type, ids/names, filters (date/status), limit/offset, allowed columns, redaction policy.
- Outputs: small JSON/row set with ids, labels, and breadcrumbs for logging.
- Steps: choose table map → build parameterized SELECT with LIMIT → apply redaction → return structured context bundle.
- References/scripts: `references/schema.md` (tables/columns), `scripts/fetch_context.py` (query builder), `references/redaction.md` (fields to mask).

## crm-write-guardrails
- Frontmatter example:
  ```
  name: crm-write-guardrails
  description: Validate and protect CRM write operations; enforce dry-run, FK/PK checks, enum validation, and circuit breakers before Lightning executes.
  ```
- Triggers: any pending write or bulk change.
- Inputs: target table, proposed changes, entity ids, user confirmation flag, dry-run preview.
- Outputs: allow/deny decision, sanitized payload, validation report, optional rollback plan.
- Steps: schema drift check → PK/FK existence → enum/status validation → select-before-update snapshot → approve/deny with reasons; on approval, pass sanitized payload to Lightning.
- References/scripts: `references/validation-checks.md`, `scripts/validate_change.py`, `references/circuit-breakers.md` (trip thresholds).

## evaluation-harness (optional)
- Frontmatter example:
  ```
  name: evaluation-harness
  description: Run CRM agent regression tests across read/write, error, and drift scenarios; use before releases or schema changes.
  ```
- Triggers: pre-release, DB/schema updates, or after agent/skill changes.
- Inputs: test catalog, connection info (Docker Postgres), seed fixtures, expected outputs.
- Outputs: pass/fail with diffs, latency metrics, and log excerpts.
- Steps: seed fixtures → run read/write/error scenarios → assert routing (CUGA vs. Lightning), pagination, redaction → report and store logs.
- References/scripts: `scripts/run_eval.py`, `references/test-cases.md` (scenario list), `assets/logging-format.txt`.

## Notes on Progressive Disclosure
- Keep SKILL.md lean (sub-500 lines); link to specific `references/*.md` for long details.
- Avoid nested references; each SKILL.md should directly point to the needed reference files.
- Mark which scripts must be executed or smoke-tested when changed; prefer deterministic scripts for payload building/validation.
