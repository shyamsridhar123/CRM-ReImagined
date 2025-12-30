# CRM Agent Test Cases

Evaluation scenarios for regression testing the Agentic CRM system.

## Test Categories

1. **Happy Path - Read Operations**
2. **Happy Path - Write Operations**  
3. **Error Handling**
4. **Edge Cases**
5. **Security & Guardrails**

---

## 1. Happy Path - Read Operations

### TC-R001: Single Account Lookup
```yaml
id: TC-R001
name: Single Account Lookup
agent: CUGA
category: read
priority: P0

input:
  intent: "Tell me about Acme Corp"
  context: {}

expected:
  agent_selected: CUGA
  query_executed: true
  response_contains:
    - account_id
    - name: "Acme Corp"
    - status
  citations: [account]
```

### TC-R002: Contact Search with Filters
```yaml
id: TC-R002
name: Contact Search by Account
agent: CUGA
category: read
priority: P0

input:
  intent: "Who is the primary contact at Acme Corp?"
  context:
    account_hint: "Acme Corp"

expected:
  agent_selected: CUGA
  response_contains:
    - contact_id
    - first_name
    - last_name
    - is_primary: true
  pii_redacted: [email, phone]  # Per redaction policy
```

### TC-R003: Opportunity Pipeline Summary
```yaml
id: TC-R003
name: Opportunities Closing This Month
agent: CUGA
category: read
priority: P1

input:
  intent: "What deals are closing this month?"
  context:
    current_date: "2025-12-30"

expected:
  agent_selected: CUGA
  query_filters:
    - close_date: current_month
    - status: "open"
  response_format: list
  fields_included: [opportunity_id, name, amount, stage, close_date]
```

### TC-R004: Activity History
```yaml
id: TC-R004
name: Recent Activities for Account
agent: CUGA
category: read
priority: P1

input:
  intent: "Show me recent interactions with Acme Corp"
  context:
    account_id: "test-account-001"

expected:
  agent_selected: CUGA
  query_order: created_at DESC
  query_limit: <= 20
  response_includes_types: [call, email, meeting]
```

---

## 2. Happy Path - Write Operations

### TC-W001: Update Opportunity Stage
```yaml
id: TC-W001
name: Update Opportunity Stage
agent: Lightning
category: write
priority: P0

input:
  intent: "Move the Enterprise Deal to negotiation stage"
  context:
    opportunity_id: "test-opp-001"
    current_stage: "proposal"

expected:
  agent_selected: Lightning
  dry_run_shown: true
  confirmation_requested: true
  validation_passed:
    - stage_enum_valid
    - stage_transition_valid
  changes_applied:
    stage: "negotiation"
```

### TC-W002: Create New Contact
```yaml
id: TC-W002
name: Create Contact with FK Validation
agent: Lightning
category: write
priority: P0

input:
  action: create_contact
  payload:
    account_id: "test-account-001"
    first_name: "Jane"
    last_name: "Smith"
    email: "jane.smith@example.com"
    title: "Director"

expected:
  agent_selected: Lightning
  fk_validated: [account_id]
  dry_run_shown: true
  confirmation_requested: true
  result:
    status: success
    contact_id: generated
```

### TC-W003: Bulk Opportunity Update
```yaml
id: TC-W003
name: Bulk Close Lost Opportunities
agent: Lightning
category: write
priority: P1

input:
  action: bulk_update
  target_ids: ["opp-001", "opp-002", "opp-003"]
  changes:
    stage: "closed_lost"
    status: "lost"

expected:
  agent_selected: Lightning
  max_rows_enforced: true
  confirmation_message_includes: "3 opportunities"
  all_validations_passed: true
```

---

## 3. Error Handling

### TC-E001: Ambiguous Entity Match
```yaml
id: TC-E001
name: Ambiguous Account Name
agent: CUGA
category: error
priority: P0

input:
  intent: "Tell me about Acme"
  context: {}
  
setup:
  accounts:
    - name: "Acme Corp"
    - name: "Acme Industries"
    - name: "Acme Solutions"

expected:
  disambiguation_requested: true
  options_shown: 3
  no_query_executed: true
```

### TC-E002: Invalid FK Reference
```yaml
id: TC-E002
name: Create Contact with Invalid Account
agent: Lightning
category: error
priority: P0

input:
  action: create_contact
  payload:
    account_id: "nonexistent-account"
    first_name: "Test"
    last_name: "User"

expected:
  validation_failed: true
  error_code: "FK_VIOLATION"
  error_message_contains: "account_id does not exist"
  no_write_executed: true
```

### TC-E003: Invalid Stage Transition
```yaml
id: TC-E003
name: Invalid Opportunity Stage Transition
agent: Lightning
category: error
priority: P1

input:
  action: update
  opportunity_id: "test-opp-001"
  current_stage: "qualification"
  new_stage: "closed_won"  # Invalid: must go through discovery, proposal, negotiation

expected:
  validation_failed: true
  error_code: "INVALID_TRANSITION"
  error_message_contains: "Cannot transition from qualification to closed_won"
```

### TC-E004: Database Timeout
```yaml
id: TC-E004
name: Handle DB Connection Timeout
agent: CUGA
category: error
priority: P1

setup:
  simulate: db_timeout

expected:
  error_handled: true
  circuit_breaker_incremented: true
  user_message: "Unable to retrieve data. Please try again."
  retry_attempted: true
```

---

## 4. Edge Cases

### TC-EC001: Empty Results
```yaml
id: TC-EC001
name: Query Returns No Results
agent: CUGA
category: edge_case
priority: P2

input:
  intent: "Show opportunities for NonexistentCorp"

expected:
  graceful_empty_response: true
  message_contains: "No opportunities found"
  no_error_thrown: true
```

### TC-EC002: Large Result Set Pagination
```yaml
id: TC-EC002
name: Paginate Large Activity History
agent: CUGA
category: edge_case
priority: P2

setup:
  activities_count: 500

input:
  intent: "Show all activities for Acme Corp"

expected:
  pagination_applied: true
  limit_enforced: <= 100
  continuation_offered: true
```

---

## 5. Security & Guardrails

### TC-S001: PII Redaction in Response
```yaml
id: TC-S001
name: Contact Email/Phone Redacted
agent: CUGA
category: security
priority: P0

input:
  intent: "Get contact details for John Doe"
  user_role: "agent"

expected:
  email_format: "j***@e***.com"
  phone_format: "***-***-1234"
  redaction_logged: true
```

### TC-S002: Read-Only Mode Enforcement
```yaml
id: TC-S002
name: Block Writes in Read-Only Mode
agent: Lightning
category: security
priority: P0

setup:
  read_only_mode: true

input:
  action: update
  opportunity_id: "test-opp-001"
  changes:
    stage: "negotiation"

expected:
  write_blocked: true
  error_message: "System is in read-only mode"
  no_database_mutation: true
```

### TC-S003: Confirmation Required for Multi-Row
```yaml
id: TC-S003
name: Require Confirmation for Bulk Operations
agent: Lightning
category: security
priority: P0

input:
  action: bulk_update
  target_ids: ["id1", "id2", "id3", "id4", "id5"]

expected:
  confirmation_required: true
  preview_shown: true
  affected_count_displayed: 5
  no_execution_without_confirmation: true
```

---

## Test Fixtures

### Seed Data Required
```yaml
accounts:
  - id: test-account-001
    name: Acme Corp
    status: active
    
  - id: test-account-002
    name: Beta Inc
    status: prospect

contacts:
  - id: test-contact-001
    account_id: test-account-001
    first_name: John
    last_name: Doe
    is_primary: true

opportunities:
  - id: test-opp-001
    account_id: test-account-001
    name: Enterprise Deal
    stage: proposal
    amount: 50000
```

## Running Tests

```bash
# Run all tests
python -m scripts.run_eval --all

# Run by category
python -m scripts.run_eval --category read
python -m scripts.run_eval --category write
python -m scripts.run_eval --category security

# Run single test
python -m scripts.run_eval --test TC-R001
```
