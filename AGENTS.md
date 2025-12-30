# Agentic CRM Blueprint

## Purpose and Success Criteria
- Deliver CRM assistance (read + guided write) using CUGA and Microsoft Agent Lightning against the local Postgres (Docker) PoC.
- Success metrics: response latency, accuracy of entity targeting (account/contact/opportunity), safe writes (no unintended updates), and auditability.
- Boundaries: no production integrations yet; writes stay scoped to the PoC DB unless explicitly toggled.

## Official Agent Repositories

### CUGA (Configurable Universal Generalist Agent)
- **Repository:** https://github.com/cuga-project/cuga-agent
- **Documentation:** https://docs.cuga.dev
- **Role:** Read-first agent for NL Q&A, summaries, and exploratory queries
- **Key Features:** Planner-executor patterns, configurable reasoning modes (fast/balanced/accurate), OpenAPI/MCP tool integration, human-in-the-loop

### Microsoft Agent Lightning
- **Repository:** https://github.com/microsoft/agent-lightning
- **Documentation:** https://microsoft.github.io/agent-lightning/
- **Role:** Write agent for structured mutations with RL-based optimization
- **Key Features:** Zero-code-change optimization, framework-agnostic, LightningStore for traces/resources, supports RL/prompt-optimization/fine-tuning

See `references/agents.md` for detailed integration guides and installation instructions.

## System Topology
- Orchestrator: routes intents, manages context assembly, and enforces guardrails.
- Agents: CUGA (natural language, read-first), Microsoft Agent Lightning (structured actions/writes).
- Data: Postgres (Docker) with CRM tables (accounts, contacts, opportunities, activities). Add table map in `references/schema.md`.
- Memory/Cache: optional in-process cache for recent entities; keep TTL short to avoid staleness.
- Observability: request/response logging, SQL trace, agent choice, retries, and redactions.

## Routing Rules
- Prefer CUGA for: natural-language Q&A, summaries, draft emails/notes, exploratory analysis, read-only flows.
- Prefer Lightning for: validated updates/inserts, bulk changes, workflow triggers, and deterministic side effects.
- Pre-flight checks: schema available, auth present, rate-limit budget, and PII redaction configured.
- Fallbacks: if Lightning write fails -> retry with backoff; if repeated failure -> surface to human; if CUGA cannot ground -> ask for disambiguation.

## Agent Roster
- CUGA
  - **Repository:** https://github.com/cuga-project/cuga-agent
  - **Installation:** `git clone https://github.com/cuga-project/cuga-agent.git && cd cuga-agent && uv sync`
  - Mission: NL intent handling, summarization, suggested next steps; safe reads by default.
  - Inputs: user intent, entity hints (names/ids), optional time windows; context bundle from retrieval.
  - Outputs: grounded answers with cited rows/ids; proposed actions (not executed) unless orchestrator escalates.
  - Tools: read-only DB access; no writes unless an explicit "execute" flag is set and guardrails pass.
  - Guardrails: deny ambiguous entity matches; require confirmation for multi-row actions; enforce PII scrubbing in responses.
  - Reasoning Modes: `fast` (simple lookups), `balanced` (complex queries), `accurate` (deep analysis)
  - Task Modes: `api` (API-only), `web` (browser), `hybrid` (combined)
- Microsoft Agent Lightning
  - **Repository:** https://github.com/microsoft/agent-lightning
  - **Installation:** `pip install agentlightning`
  - Mission: structured mutations and workflows (create/update records, status changes, assignments).
  - Inputs: validated entity ids, proposed field changes, invariants/validation checklist, dry-run preview if supported.
  - Outputs: commit result with changed rows/ids; rollback/failure reason.
  - Tools: write-enabled DB or service endpoint; can read for validation; must log full payload and affected ids.
  - Guardrails: dry-run/select-before-update; status/enum validation; transactional writes where possible.
  - Training: `agl.emit_action()`, `agl.emit_reward()` for RL optimization via LightningStore
- Supporting helpers
  - Retriever: builds scoped SQL based on entity type, ids, and filters; enforces LIMIT/pagination.
  - Validator: checks schema drift, PK/foreign-key presence, enum/status values.
  - Monitor: circuit breaker on repeated DB or agent errors; emits alerts.
## Context and Memory
- Context sources: Postgres CRM tables; optionally cached recent interactions; user identity/permissions (if available).
- Freshness: treat DB as source of truth; cache only small, short-lived slices; invalidate on writes.
- PII handling: redact emails/phones in logs; mask sensitive fields unless user role allows.

## Tools and Integrations
- Postgres (Docker): host/port (e.g., `localhost:5432`), DB name, schemas/tables; credentials stored in env/secret store.
- ORM/driver: specify client and pooling; set sane timeouts; enforce read vs. write connections.
- Auth: local for PoC; note path to secrets file/env vars; rotate when moving beyond PoC.
- Rate limits and retries: set max attempts, jittered backoff; mark idempotent vs. non-idempotent calls.

## Operational Policies
- Logging: request id, user id (if any), agent selected, SQL executed, rows touched, errors, retries, redactions applied.
- Redaction: scrub PII and secrets before persistence; avoid logging full payloads when unnecessary.
- Incident triggers: error spikes, timeout spikes, repeated schema drift, write rejections; trip circuit breaker and require human review.
- Safety switches: global read-only mode toggle; kill-switch for Lightning writes.

## Evaluation and QA
- Happy paths: read single entity, read with filters, summarize notes, propose next steps.
- Write paths: update opportunity stage with validation; create contact with FK to account; bulk status change with confirmation.
- Failure modes: missing entity, ambiguous match, bad auth, schema drift, DB timeout, partial write rollback.
- Regression checks: assert correct routing (CUGA vs. Lightning), safe pagination, redaction in logs, and no writes when read-only is enabled.
