````markdown
# Quote Builder Skill

## Metadata
```yaml
id: quote-builder
version: 1.0.0
agent: Microsoft Agent Lightning
type: mutation
parent_skill: lightning-crm-ops
```

## Mission
Create, update, and manage sales quotes with line items, pricing calculations, and status transitions. This sub-agent handles quote lifecycle from draft to acceptance, including product lookups, auto-calculation, and expiration management.

## Inputs

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| action | string | ✅ | Action: create, update, add_line_item, update_line_item, remove_line_item, submit, accept, reject, expire, clone |
| quote_id | string | ❌ | Quote ID (required for update actions) |
| opportunity_id | string | ❌ | Linked opportunity ID |
| account_id | string | ❌ | Customer account ID |
| contact_id | string | ❌ | Primary contact ID |
| quote_name | string | ❌ | Quote name |
| expiration_date | string | ❌ | Expiration date (ISO 8601) |
| line_items | array | ❌ | Array of line item objects |
| line_item | object | ❌ | Single line item (for add/update operations) |
| line_item_id | string | ❌ | Line item ID (for update/remove) |
| discount | number | ❌ | Quote-level discount |
| tax | number | ❌ | Tax amount |
| shipping | number | ❌ | Shipping cost |
| owner_id | string | ❌ | Quote owner |
| dry_run | boolean | ❌ | Preview only (default: true) |
| user_confirmed | boolean | ❌ | User has confirmed |

### Line Item Object
```json
{
  "product_id": "prod-123",
  "quantity": 5,
  "unit_price": 1000.00,
  "discount_percent": 10,
  "description": "Optional line note"
}
```

### Example Input (Create Quote)
```json
{
  "action": "create",
  "opportunity_id": "opp-456",
  "account_id": "acc-789",
  "contact_id": "con-123",
  "quote_name": "Enterprise License Q1 2025",
  "expiration_date": "2025-02-28",
  "line_items": [
    { "product_id": "prod-001", "quantity": 10, "unit_price": 500.00 },
    { "product_id": "prod-002", "quantity": 1, "unit_price": 2500.00, "discount_percent": 10 }
  ],
  "tax": 450.00,
  "shipping": 50.00,
  "dry_run": true
}
```

## Outputs

| Field | Type | Description |
|-------|------|-------------|
| status | string | success, error, preview, awaiting_confirmation |
| quote_id | string | Quote ID |
| quote_number | string | Generated quote number |
| line_items | array | Line items with computed totals |
| pricing_summary | object | subtotal, discount, tax, shipping, total |
| validation_report | object | Validation results |
| error | object | Error details if failed |

### Example Output (Preview)
```json
{
  "status": "preview",
  "quote_id": "[new]",
  "quote_number": "Q-2025-00042",
  "quote_name": "Enterprise License Q1 2025",
  "opportunity_id": "opp-456",
  "account_id": "acc-789",
  "line_items": [
    {
      "line_item_id": "[new-1]",
      "product_id": "prod-001",
      "product_name": "Standard License",
      "product_code": "LIC-STD",
      "quantity": 10,
      "unit_price": 500.00,
      "discount_percent": 0,
      "total_price": 5000.00
    },
    {
      "line_item_id": "[new-2]",
      "product_id": "prod-002",
      "product_name": "Premium Support",
      "product_code": "SUP-PREM",
      "quantity": 1,
      "unit_price": 2500.00,
      "discount_percent": 10,
      "total_price": 2250.00
    }
  ],
  "pricing_summary": {
    "subtotal": 7250.00,
    "discount": 0,
    "tax": 450.00,
    "shipping": 50.00,
    "total": 7750.00
  },
  "validation_report": {
    "products_active": "passed",
    "fk_checks": "passed",
    "expiration_valid": "passed"
  },
  "awaiting_confirmation": true
}
```

### Example Output (Success)
```json
{
  "status": "success",
  "quote_id": "quote-new-123",
  "quote_number": "Q-2025-00042",
  "line_items_created": 2,
  "pricing_summary": {
    "subtotal": 7250.00,
    "discount": 0,
    "tax": 450.00,
    "shipping": 50.00,
    "total": 7750.00
  },
  "executed_at": "2025-12-30T15:00:00Z"
}
```

## Actions Reference

### create
Create a new quote with optional line items.

| Required | Optional |
|----------|----------|
| quote_name | opportunity_id, account_id, contact_id, expiration_date, line_items, discount, tax, shipping, owner_id |

### update
Update quote header fields.

| Required | Optional |
|----------|----------|
| quote_id | quote_name, expiration_date, discount, tax, shipping, contact_id |

### add_line_item
Add a line item to an existing quote.

| Required | Optional |
|----------|----------|
| quote_id, line_item.product_id, line_item.quantity | line_item.unit_price (defaults to product.unit_price), line_item.discount, line_item.description |

### update_line_item
Update an existing line item.

| Required | Optional |
|----------|----------|
| quote_id, line_item_id | quantity, unit_price, discount, description |

### remove_line_item
Remove a line item from a quote.

| Required |
|----------|
| quote_id, line_item_id |

### submit
Change quote status from Draft → Pending.

| Required |
|----------|
| quote_id |

### accept
Change quote status from Pending → Accepted. Optionally syncs amount to opportunity.

| Required | Optional |
|----------|----------|
| quote_id | sync_to_opportunity (default: true) |

### reject
Change quote status from Pending → Rejected.

| Required | Optional |
|----------|----------|
| quote_id | rejection_reason |

### expire
Mark quote as Expired (manual or automatic based on expiration_date).

| Required |
|----------|
| quote_id |

### clone
Create a copy of an existing quote with new quote_number and Draft status.

| Required | Optional |
|----------|----------|
| quote_id | quote_name (defaults to "Copy of {original}") |

## Workflow

### Create Quote Flow
```
1. Validate required fields (quote_name)
2. Validate FKs (opportunity_id, account_id, contact_id, owner_id)
3. Generate quote_number (Q-YYYY-NNNNN format)
4. For each line_item:
   a. Validate product_id exists
   b. Check product.is_active = true
   c. Fetch product_name, product_code if not provided
   d. Use product.unit_price if line_item.unit_price not provided
   e. Calculate line_total = (quantity * unit_price) - discount
5. Calculate subtotal (sum of line_totals)
6. Calculate total = subtotal - quote_discount + tax + shipping
7. If dry_run=true → return preview
8. If user_confirmed=false → request confirmation
9. BEGIN TRANSACTION
   a. Insert quote record
   b. Insert quote_line_items
   c. Update quote with computed pricing
10. COMMIT TRANSACTION
11. Return success with quote_id and pricing
```

### Status Transition Flow
```
Draft ──submit──► Pending ──accept──► Accepted
                    │
                    ├──reject──► Rejected
                    │
                    └──expire──► Expired

Accepted ───(no further transitions)

Rejected ──clone──► Draft (new quote)
Expired ──clone──► Draft (new quote)
```

## Pricing Calculations

```
For each line item:
  total_price = quantity × unit_price × (1 - discount_percent/100)

Quote totals:
  subtotal = Σ(total_prices)
  total = subtotal - quote_discount + tax + shipping
```

### Auto-Recalculation Triggers
- Line item added/updated/removed → recalculate subtotal and total
- Quote discount changed → recalculate total
- Tax or shipping changed → recalculate total

## Guardrails

- ✅ Always show pricing preview before commit
- ✅ Require user confirmation for status changes
- ✅ Validate all products are active before adding
- ✅ Snapshot product_name and product_code at line item creation
- ✅ Auto-calculate totals on any pricing change
- ✅ Use transactions for quote + line items creation
- ✅ Warn if expiration_date is in the past
- ✅ Block line item changes on Accepted/Rejected/Expired quotes
- ❌ Do NOT allow quantity ≤ 0
- ❌ Do NOT allow negative unit_price
- ❌ Do NOT modify Accepted quotes (clone instead)
- ❌ Do NOT add inactive products

## Status Transition Rules

| Current Status | Allowed Transitions | Blocked |
|----------------|---------------------|---------|
| Draft | submit → Pending | accept, reject, expire |
| Pending | accept, reject, expire | submit |
| Accepted | (none) | All modifications |
| Rejected | clone → new Draft | All modifications |
| Expired | clone → new Draft | All modifications |

## Validations

### Quote Create/Update
| Check | Rule | Blocking |
|-------|------|----------|
| quote_name | Required, non-empty | ✅ Yes |
| opportunity_id | Must exist in opportunities | ✅ Yes |
| account_id | Must exist in accounts | ✅ Yes |
| contact_id | Must exist in contacts | ✅ Yes |
| owner_id | Must exist in users | ✅ Yes |
| expiration_date | Must be future date (warn if past) | ⚠️ Warning |
| status | Must be valid enum | ✅ Yes |

### Line Item Validations
| Check | Rule | Blocking |
|-------|------|----------|
| product_id | Must exist in products | ✅ Yes |
| product active | product.is_active = true | ✅ Yes |
| quantity | Must be > 0 | ✅ Yes |
| unit_price | Must be ≥ 0 | ✅ Yes |
| discount_percent | Must be ≥ 0 and ≤ 100 | ✅ Yes |

## Dependencies

- `scripts/build_quote.py` — Quote building logic
- `scripts/calculate_pricing.py` — Pricing calculations
- `scripts/validate_change.py` — Validation engine
- `references/lightning-payloads.md` — Payload templates
- `references/validation-checks.md` — Validation rules
- `references/schema.md` — Quote and product schemas

## Error Handling

| Error | Response |
|-------|----------|
| QUOTE_NOT_FOUND | "Quote with ID {quote_id} does not exist" |
| PRODUCT_NOT_FOUND | "Product {product_id} does not exist" |
| PRODUCT_INACTIVE | "Product '{name}' is inactive and cannot be added" |
| INVALID_QUANTITY | "Quantity must be greater than 0" |
| INVALID_PRICE | "Unit price cannot be negative" |
| INVALID_DISCOUNT | "Discount percent must be between 0 and 100" |
| INVALID_STATUS_TRANSITION | "Cannot transition from {current} to {target}" |
| QUOTE_LOCKED | "Quote is {status} and cannot be modified" |
| LINE_ITEM_NOT_FOUND | "Line item {id} not found on quote {quote_id}" |
| EXPIRED_QUOTE | "Quote has expired and cannot be submitted" |

## Confirmation Flows

### Create Quote
```
User: "Create a quote for the Acme opportunity with 10 standard licenses"
           ↓
[Lookup opportunity, products, calculate pricing]
           ↓
Agent: "I'll create a new quote for Acme Corp:
        
        📄 Quote: Acme Corp License Quote
        📅 Expires: 2025-02-28
        
        Line Items:
        ┌─────────────────────┬─────┬──────────┬──────────┐
        │ Product             │ Qty │ Price    │ Total    │
        ├─────────────────────┼─────┼──────────┼──────────┤
        │ Standard License    │ 10  │ $500.00  │ $5,000   │
        └─────────────────────┴─────┴──────────┴──────────┘
        
        Subtotal: $5,000.00
        Tax:      $0.00
        Total:    $5,000.00
        
        Create this quote? (yes/no)"
           ↓
User: "yes"
           ↓
Agent: "✅ Quote created: Q-2025-00042
        Status: Draft
        Total: $5,000.00"
```

### Submit for Approval
```
User: "Submit the Acme quote"
           ↓
Agent: "I'll submit quote Q-2025-00042 for approval:
        
        Status change: Draft → Pending
        Total: $5,000.00
        Expires: 2025-02-28
        
        Submit this quote? (yes/no)"
           ↓
User: "yes"
           ↓
Agent: "✅ Quote submitted for approval"
```

### Accept Quote
```
User: "Accept the quote and update the opportunity"
           ↓
Agent: "I'll accept quote Q-2025-00042:
        
        Status change: Pending → Accepted
        Total: $5,000.00
        
        This will also update the opportunity amount to $5,000.00
        
        Confirm? (yes/no)"
           ↓
User: "yes"
           ↓
Agent: "✅ Quote accepted!
        ✅ Opportunity amount updated to $5,000.00"
```

## Sync to Opportunity

When a quote is accepted with `sync_to_opportunity: true`:
1. Update `opportunities.amount` to quote total
2. Optionally update `opportunities.stage` to "Proposal" or "Negotiation"
3. Log the sync action

```json
{
  "action": "accept",
  "quote_id": "quote-123",
  "sync_to_opportunity": true,
  "opportunity_updates": {
    "amount": 7750.00,
    "stage": "Proposal"
  }
}
```

````
