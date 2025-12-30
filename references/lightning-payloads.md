# Microsoft Agent Lightning Payload Templates

Structured payload templates for CRM mutations via Microsoft Agent Lightning.

## Payload Structure

All Lightning actions follow this base structure:

```json
{
  "action": "<action_type>",
  "entity": "<entity_type>",
  "target_id": "<uuid>",
  "changes": { },
  "validation": {
    "dry_run": true,
    "require_confirmation": true
  },
  "metadata": {
    "request_id": "<uuid>",
    "user_id": "<uuid>",
    "timestamp": "<ISO8601>"
  }
}
```

## Action Types

### CREATE

#### Create Contact
```json
{
  "action": "create",
  "entity": "contact",
  "changes": {
    "account_id": "abc-123",
    "first_name": "John",
    "last_name": "Doe",
    "email": "john.doe@example.com",
    "title": "VP Sales",
    "is_primary": false
  },
  "validation": {
    "dry_run": true,
    "fk_checks": ["account_id"],
    "require_confirmation": true
  }
}
```

#### Create Opportunity
```json
{
  "action": "create",
  "entity": "opportunity",
  "changes": {
    "account_id": "abc-123",
    "contact_id": "contact-456",
    "name": "Enterprise License Deal",
    "amount": 50000.00,
    "currency": "USD",
    "stage": "qualification",
    "probability": 20,
    "close_date": "2025-03-31"
  },
  "validation": {
    "dry_run": true,
    "fk_checks": ["account_id", "contact_id"],
    "enum_checks": ["stage"],
    "require_confirmation": true
  }
}
```

### UPDATE

#### Update Opportunity Stage
```json
{
  "action": "update",
  "entity": "opportunity",
  "target_id": "opp-789",
  "changes": {
    "stage": "negotiation",
    "probability": 60
  },
  "validation": {
    "dry_run": true,
    "select_before_update": true,
    "enum_checks": ["stage"],
    "range_checks": { "probability": [0, 100] },
    "require_confirmation": true
  }
}
```

#### Update Account Status
```json
{
  "action": "update",
  "entity": "account",
  "target_id": "abc-123",
  "changes": {
    "status": "inactive"
  },
  "validation": {
    "dry_run": true,
    "enum_checks": ["status"],
    "cascade_check": true,
    "require_confirmation": true
  }
}
```

### BULK OPERATIONS

#### Bulk Status Update
```json
{
  "action": "bulk_update",
  "entity": "opportunity",
  "target_ids": ["opp-1", "opp-2", "opp-3"],
  "changes": {
    "stage": "closed_lost",
    "status": "closed"
  },
  "validation": {
    "dry_run": true,
    "max_affected_rows": 10,
    "require_confirmation": true
  }
}
```

### DELETE (Soft)

#### Deactivate Contact
```json
{
  "action": "soft_delete",
  "entity": "contact",
  "target_id": "contact-456",
  "changes": {
    "status": "inactive"
  },
  "validation": {
    "dry_run": true,
    "cascade_check": true,
    "require_confirmation": true
  }
}
```

## Response Format

### Success
```json
{
  "status": "success",
  "action": "update",
  "entity": "opportunity",
  "affected_ids": ["opp-789"],
  "rows_affected": 1,
  "changes_applied": {
    "stage": { "old": "proposal", "new": "negotiation" },
    "probability": { "old": 40, "new": 60 }
  },
  "metadata": {
    "request_id": "req-abc",
    "executed_at": "2025-12-30T10:30:00Z",
    "execution_time_ms": 45
  }
}
```

### Failure
```json
{
  "status": "error",
  "error_code": "FK_VIOLATION",
  "message": "Referenced account_id does not exist",
  "action": "create",
  "entity": "contact",
  "rollback_performed": true,
  "metadata": {
    "request_id": "req-def",
    "failed_at": "2025-12-30T10:31:00Z"
  }
}
```

### Dry-Run Preview
```json
{
  "status": "preview",
  "action": "update",
  "entity": "opportunity",
  "would_affect": {
    "ids": ["opp-789"],
    "current_values": { "stage": "proposal", "probability": 40 },
    "proposed_values": { "stage": "negotiation", "probability": 60 }
  },
  "validation_passed": true,
  "awaiting_confirmation": true
}
```

## Validation Flags

| Flag | Description |
|------|-------------|
| `dry_run` | Preview changes without committing |
| `select_before_update` | Fetch current values before mutation |
| `fk_checks` | Validate foreign key references |
| `enum_checks` | Validate against allowed enum values |
| `range_checks` | Validate numeric ranges |
| `cascade_check` | Check for dependent records |
| `require_confirmation` | Require explicit user confirmation |
| `max_affected_rows` | Limit bulk operation scope |
| `product_active_check` | Verify products are active (quotes) |
| `lead_status_check` | Verify lead status allows conversion |
| `not_already_converted` | Block if lead already converted |
| `quote_status_check` | Verify quote status allows modification |
| `expiration_check` | Warn/block if quote expired |

---

## Lead Conversion Payloads

### Convert Lead (Full)
```json
{
  "action": "convert",
  "entity": "lead",
  "target_id": "lead-789",
  "changes": {
    "create_account": true,
    "create_contact": true,
    "create_opportunity": true,
    "opportunity_name": "Acme Corp Enterprise Deal",
    "opportunity_amount": 75000.00,
    "opportunity_stage": "Qualification",
    "opportunity_close_date": "2025-06-30"
  },
  "validation": {
    "dry_run": true,
    "lead_status_check": ["Qualified", "Contacted"],
    "not_already_converted": true,
    "fk_checks": ["owner_id"],
    "require_confirmation": true
  },
  "metadata": {
    "request_id": "req-conv-001",
    "user_id": "user-abc",
    "timestamp": "2025-12-30T14:00:00Z"
  }
}
```

### Convert Lead (Use Existing Account)
```json
{
  "action": "convert",
  "entity": "lead",
  "target_id": "lead-789",
  "changes": {
    "create_account": false,
    "existing_account_id": "acc-existing-123",
    "create_contact": true,
    "create_opportunity": true,
    "opportunity_name": "Expansion Deal"
  },
  "validation": {
    "dry_run": true,
    "lead_status_check": ["Qualified"],
    "fk_checks": ["existing_account_id"],
    "require_confirmation": true
  }
}
```

### Lead Conversion Response (Preview)
```json
{
  "status": "preview",
  "action": "convert",
  "entity": "lead",
  "would_create": {
    "account": {
      "account_name": "Acme Corp",
      "industry": "Technology",
      "mapped_from": ["company_name", "industry"]
    },
    "contact": {
      "first_name": "John",
      "last_name": "Smith",
      "email": "[REDACTED]",
      "mapped_from": ["first_name", "last_name", "email"]
    },
    "opportunity": {
      "opportunity_name": "Acme Corp Enterprise Deal",
      "amount": 75000.00,
      "stage": "Qualification"
    }
  },
  "lead_update": {
    "is_converted": true,
    "lead_status": "Converted"
  },
  "validation_passed": true,
  "awaiting_confirmation": true
}
```

### Lead Conversion Response (Success)
```json
{
  "status": "success",
  "action": "convert",
  "entity": "lead",
  "lead_id": "lead-789",
  "created_entities": {
    "account_id": "acc-new-123",
    "contact_id": "con-new-456",
    "opportunity_id": "opp-new-789"
  },
  "lead_updated": {
    "is_converted": true,
    "converted_account_id": "acc-new-123",
    "converted_contact_id": "con-new-456",
    "converted_opportunity_id": "opp-new-789",
    "converted_date": "2025-12-30T14:00:00Z",
    "lead_status": "Converted"
  },
  "transaction_id": "txn-abc-123",
  "metadata": {
    "request_id": "req-conv-001",
    "executed_at": "2025-12-30T14:00:00Z"
  }
}
```

---

## Quote Builder Payloads

### Create Quote with Line Items
```json
{
  "action": "create",
  "entity": "quote",
  "changes": {
    "opportunity_id": "opp-456",
    "account_id": "acc-789",
    "contact_id": "con-123",
    "quote_name": "Enterprise License Q1 2025",
    "expiration_date": "2025-02-28",
    "line_items": [
      {
        "product_id": "prod-001",
        "quantity": 10,
        "unit_price": 500.00
      },
      {
        "product_id": "prod-002",
        "quantity": 1,
        "unit_price": 2500.00,
        "discount_percent": 10,
        "description": "First year discount"
      }
    ],
    "tax": 450.00,
    "shipping": 50.00
  },
  "validation": {
    "dry_run": true,
    "fk_checks": ["opportunity_id", "account_id", "contact_id", "line_items.product_id"],
    "product_active_check": true,
    "require_confirmation": true
  },
  "metadata": {
    "request_id": "req-quote-001",
    "user_id": "user-abc",
    "timestamp": "2025-12-30T15:00:00Z"
  }
}
```

### Add Line Item to Quote
```json
{
  "action": "add_line_item",
  "entity": "quote",
  "target_id": "quote-123",
  "changes": {
    "line_item": {
      "product_id": "prod-003",
      "quantity": 5,
      "unit_price": 200.00,
      "discount_percent": 0,
      "description": "Additional modules"
    }
  },
  "validation": {
    "dry_run": true,
    "fk_checks": ["line_item.product_id"],
    "product_active_check": true,
    "quote_status_check": ["Draft"],
    "require_confirmation": true
  }
}
```

### Update Line Item
```json
{
  "action": "update_line_item",
  "entity": "quote",
  "target_id": "quote-123",
  "changes": {
    "line_item_id": "li-456",
    "quantity": 15,
    "discount_percent": 5
  },
  "validation": {
    "dry_run": true,
    "quote_status_check": ["Draft"],
    "require_confirmation": true
  }
}
```

### Remove Line Item
```json
{
  "action": "remove_line_item",
  "entity": "quote",
  "target_id": "quote-123",
  "changes": {
    "line_item_id": "li-456"
  },
  "validation": {
    "dry_run": true,
    "quote_status_check": ["Draft"],
    "require_confirmation": true
  }
}
```

### Submit Quote (Draft → Pending)
```json
{
  "action": "submit",
  "entity": "quote",
  "target_id": "quote-123",
  "changes": {
    "status": "Pending"
  },
  "validation": {
    "dry_run": true,
    "quote_status_check": ["Draft"],
    "expiration_check": true,
    "require_confirmation": true
  }
}
```

### Accept Quote (Pending → Accepted)
```json
{
  "action": "accept",
  "entity": "quote",
  "target_id": "quote-123",
  "changes": {
    "status": "Accepted",
    "sync_to_opportunity": true
  },
  "validation": {
    "dry_run": true,
    "quote_status_check": ["Pending"],
    "require_confirmation": true
  }
}
```

### Clone Quote
```json
{
  "action": "clone",
  "entity": "quote",
  "target_id": "quote-123",
  "changes": {
    "quote_name": "Enterprise License Q2 2025 (Revised)"
  },
  "validation": {
    "dry_run": true,
    "require_confirmation": true
  }
}
```

### Quote Create Response (Preview)
```json
{
  "status": "preview",
  "action": "create",
  "entity": "quote",
  "would_create": {
    "quote_number": "Q-2025-00042",
    "quote_name": "Enterprise License Q1 2025",
    "status": "Draft",
    "line_items": [
      {
        "product_id": "prod-001",
        "product_name": "Standard License",
        "product_code": "LIC-STD",
        "quantity": 10,
        "unit_price": 500.00,
        "discount_percent": 0,
        "total_price": 5000.00
      },
      {
        "product_id": "prod-002",
        "product_name": "Premium Support",
        "product_code": "SUP-PREM",
        "quantity": 1,
        "unit_price": 2500.00,
        "discount_percent": 10,
        "total_price": 2250.00
      }
    ],
    "pricing": {
      "subtotal": 7250.00,
      "discount": 0,
      "tax": 450.00,
      "shipping": 50.00,
      "total": 7750.00
    }
  },
  "validation_passed": true,
  "awaiting_confirmation": true
}
```

### Quote Create Response (Success)
```json
{
  "status": "success",
  "action": "create",
  "entity": "quote",
  "quote_id": "quote-new-123",
  "quote_number": "Q-2025-00042",
  "line_items_created": 2,
  "pricing": {
    "subtotal": 7250.00,
    "discount": 0,
    "tax": 450.00,
    "shipping": 50.00,
    "total": 7750.00
  },
  "metadata": {
    "request_id": "req-quote-001",
    "executed_at": "2025-12-30T15:00:00Z"
  }
}
```

### Quote Accept Response (with Sync)
```json
{
  "status": "success",
  "action": "accept",
  "entity": "quote",
  "quote_id": "quote-123",
  "changes_applied": {
    "status": { "old": "Pending", "new": "Accepted" }
  },
  "opportunity_synced": {
    "opportunity_id": "opp-456",
    "amount": { "old": 50000.00, "new": 7750.00 }
  },
  "metadata": {
    "request_id": "req-accept-001",
    "executed_at": "2025-12-30T16:00:00Z"
  }
}
```
