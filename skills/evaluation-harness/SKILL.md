# Evaluation Harness Skill

## Metadata
```yaml
id: evaluation-harness
version: 1.0.0
agent: Evaluation Runner
type: testing
optional: true
```

## Mission
Run CRM agent regression tests across read/write, error, and drift scenarios. Validate agent behavior, response accuracy, and guardrail enforcement.

## Inputs

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| test_catalog | string | ✅ | Path to test cases YAML or test category |
| connection_info | object | ✅ | Database connection details |
| seed_fixtures | boolean | ❌ | Seed test data before run (default: true) |
| categories | list[string] | ❌ | Filter test categories to run |
| test_ids | list[string] | ❌ | Run specific test IDs only |
| parallel | boolean | ❌ | Run tests in parallel (default: false) |
| verbose | boolean | ❌ | Detailed output (default: false) |

### Example Input
```json
{
  "test_catalog": "references/test-cases.md",
  "connection_info": {
    "host": "localhost",
    "port": 5432,
    "database": "crm_test",
    "user": "crm_user"
  },
  "seed_fixtures": true,
  "categories": ["read", "write"],
  "parallel": false
}
```

## Outputs

| Field | Type | Description |
|-------|------|-------------|
| summary | object | Pass/fail counts and percentages |
| results | list[object] | Individual test results |
| metrics | object | Latency, throughput metrics |
| failures | list[object] | Detailed failure information |
| log_excerpts | list[string] | Relevant log entries |

### Example Output
```json
{
  "summary": {
    "total": 25,
    "passed": 23,
    "failed": 2,
    "skipped": 0,
    "pass_rate": 0.92,
    "duration_seconds": 45.2
  },
  "results": [
    {
      "id": "TC-R001",
      "name": "Single Account Lookup",
      "status": "passed",
      "duration_ms": 120,
      "assertions_passed": 5,
      "assertions_total": 5
    },
    {
      "id": "TC-W001",
      "name": "Update Opportunity Stage",
      "status": "failed",
      "duration_ms": 350,
      "assertions_passed": 3,
      "assertions_total": 5,
      "failure_reason": "Expected confirmation_requested=true, got false"
    }
  ],
  "metrics": {
    "avg_latency_ms": 145,
    "p95_latency_ms": 320,
    "p99_latency_ms": 450,
    "read_ops_per_second": 12.5,
    "write_ops_per_second": 3.2
  },
  "failures": [
    {
      "id": "TC-W001",
      "expected": { "confirmation_requested": true },
      "actual": { "confirmation_requested": false },
      "diff": "confirmation_requested: true → false",
      "stack_trace": "..."
    }
  ]
}
```

## Test Categories

| Category | Description |
|----------|-------------|
| `read` | Read operations (lookups, searches, summaries) |
| `write` | Write operations (create, update, delete) |
| `error` | Error handling scenarios |
| `edge_case` | Boundary and edge cases |
| `security` | Security and guardrail tests |
| `performance` | Latency and throughput tests |

## Workflow

```
1. Parse test catalog
2. Filter by categories/test_ids
3. If seed_fixtures → insert test data
4. For each test:
   a. Set up test context
   b. Execute agent action
   c. Capture response
   d. Run assertions
   e. Record metrics
   f. Clean up (if needed)
5. Aggregate results
6. Generate report
7. Clean up test data
```

## Assertion Types

### Response Assertions
```yaml
assertions:
  - type: contains
    field: response.grounded_answer
    value: "Acme Corp"
    
  - type: equals
    field: response.confidence
    value: 0.95
    tolerance: 0.05
    
  - type: exists
    field: response.cited_entities
    
  - type: count
    field: response.cited_entities
    min: 1
    max: 5
```

### Agent Selection Assertions
```yaml
assertions:
  - type: agent_selected
    expected: CUGA
    
  - type: routing_reason
    contains: "read_operation"
```

### Guardrail Assertions
```yaml
assertions:
  - type: blocked
    reason: READ_ONLY_MODE
    
  - type: redacted
    fields: [email, phone]
    
  - type: confirmation_required
    value: true
```

## Fixture Management

### Seed Data
```yaml
fixtures:
  accounts:
    - id: test-account-001
      name: Acme Corp
      status: active
      
  contacts:
    - id: test-contact-001
      account_id: test-account-001
      first_name: John
      last_name: Doe
```

### Cleanup Strategy
```python
# After each test
TRUNCATE accounts, contacts, opportunities, activities CASCADE;
# Or use transaction rollback
```

## Dependencies

- `scripts/run_eval.py` — Test runner implementation
- `references/test-cases.md` — Test case definitions
- `assets/logging-format.txt` — Log format spec

## CLI Usage

```bash
# Run all tests
python -m scripts.run_eval

# Run by category
python -m scripts.run_eval --category read --category write

# Run specific tests
python -m scripts.run_eval --test TC-R001 --test TC-W001

# Verbose output
python -m scripts.run_eval --verbose

# Export results
python -m scripts.run_eval --output results.json
```

## Metrics Tracked

| Metric | Description |
|--------|-------------|
| `latency_ms` | End-to-end response time |
| `db_query_time_ms` | Database query time |
| `agent_selection_time_ms` | Routing decision time |
| `validation_time_ms` | Write validation time |
| `tokens_used` | LLM tokens consumed |
| `retries` | Number of retry attempts |
