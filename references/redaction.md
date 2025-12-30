# PII Redaction Policy

Fields and rules for masking personally identifiable information (PII) in CRM operations.

## PII Fields by Entity

### Contacts
| Field | Redaction Level | Masked Format |
|-------|-----------------|---------------|
| email | MEDIUM | `j***@e***.com` |
| phone | HIGH | `***-***-1234` (last 4 only) |

### Accounts
| Field | Redaction Level | Masked Format |
|-------|-----------------|---------------|
| phone | LOW | Full visible (business number) |
| email | LOW | Full visible (business email) |

### Activities
| Field | Redaction Level | Masked Format |
|-------|-----------------|---------------|
| description | CONTEXT | Scan for PII patterns, redact inline |

## Redaction Levels

```python
class RedactionLevel:
    NONE = "none"      # No redaction, full visibility
    LOW = "low"        # Business info, usually visible
    MEDIUM = "medium"  # Partial mask
    HIGH = "high"      # Heavy mask, minimal visible
    FULL = "full"      # Complete redaction [REDACTED]
```

## Context-Based Redaction

For free-text fields (descriptions, notes), scan for:

### Patterns to Detect and Redact
```python
PII_PATTERNS = {
    "email": r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}",
    "phone": r"(\+\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}",
    "ssn": r"\d{3}-\d{2}-\d{4}",
    "credit_card": r"\d{4}[-\s]?\d{4}[-\s]?\d{4}[-\s]?\d{4}",
}
```

## Redaction Functions

```python
def redact_email(email: str) -> str:
    """j***@e***.com format"""
    if not email:
        return ""
    parts = email.split("@")
    if len(parts) != 2:
        return "[REDACTED]"
    local = parts[0][0] + "***"
    domain = parts[1].split(".")[0][0] + "***." + parts[1].split(".")[-1]
    return f"{local}@{domain}"

def redact_phone(phone: str) -> str:
    """Show last 4 digits only"""
    digits = ''.join(filter(str.isdigit, phone))
    if len(digits) < 4:
        return "[REDACTED]"
    return f"***-***-{digits[-4:]}"

def redact_text(text: str, patterns: dict) -> str:
    """Scan free text and redact PII patterns"""
    import re
    for name, pattern in patterns.items():
        text = re.sub(pattern, f"[{name.upper()}_REDACTED]", text)
    return text
```

## Role-Based Visibility

| Role | Contact Email | Contact Phone | Activity Notes |
|------|---------------|---------------|----------------|
| admin | Full | Full | Full |
| manager | Full | Partial | Full |
| agent | Partial | Partial | Full |
| viewer | Partial | Redacted | Partial |
| api | Configurable | Configurable | Redacted |

## Logging Redaction

**Always redact in logs:**
- All contact emails and phones
- Any field marked HIGH or FULL
- Free-text content by default

**Log format:**
```
[2025-12-30T10:30:00Z] QUERY contact_id=abc-123 email=[REDACTED] phone=[REDACTED]
```

## Agent Response Redaction

CUGA responses must apply redaction before returning to user:

```python
def prepare_response(data: dict, user_role: str) -> dict:
    """Apply role-based redaction to response data"""
    redaction_config = get_redaction_config(user_role)
    for field, level in redaction_config.items():
        if field in data:
            data[field] = apply_redaction(data[field], level)
    return data
```

## Audit Trail

All redaction operations should be logged (without the original values):
```python
{
    "event": "pii_redaction",
    "entity": "contact",
    "entity_id": "abc-123",
    "fields_redacted": ["email", "phone"],
    "user_role": "agent",
    "timestamp": "2025-12-30T10:30:00Z"
}
```
