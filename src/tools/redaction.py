"""
PII Redaction utilities for CRM data.

Ensures sensitive fields are masked in logs and agent responses.
"""

import re
from dataclasses import dataclass
from enum import Enum
from typing import Any


class RedactionLevel(Enum):
    """Redaction strictness levels."""
    NONE = "none"       # No redaction (dev mode)
    PARTIAL = "partial" # Partial masking (show first/last chars)
    FULL = "full"       # Complete redaction


@dataclass
class RedactionPolicy:
    """Configuration for PII redaction."""
    level: RedactionLevel
    pii_fields: frozenset[str]
    
    @classmethod
    def default(cls) -> "RedactionPolicy":
        """Default policy with standard PII fields."""
        return cls(
            level=RedactionLevel.PARTIAL,
            pii_fields=frozenset({
                "email",
                "email_secondary",
                "phone",
                "phone_business",
                "phone_mobile",
                "phone_home",
                "mobile",
                "fax",
                "email_to",
                "email_cc",
                "email_bcc",
                "email_body",
            }),
        )


def redact_value(value: Any, field_name: str, policy: RedactionPolicy) -> Any:
    """Redact a single value based on policy."""
    if policy.level == RedactionLevel.NONE:
        return value
    
    if field_name.lower() not in policy.pii_fields:
        return value
    
    if value is None:
        return None
    
    str_value = str(value)
    
    if policy.level == RedactionLevel.FULL:
        return "[REDACTED]"
    
    # Partial redaction
    if "@" in str_value:  # Email
        parts = str_value.split("@")
        local = parts[0]
        domain = parts[1] if len(parts) > 1 else ""
        if len(local) <= 2:
            redacted_local = "*" * len(local)
        else:
            redacted_local = local[0] + "*" * (len(local) - 2) + local[-1]
        return f"{redacted_local}@{domain}"
    
    elif re.match(r"^[\d\s\-\+\(\)]+$", str_value):  # Phone
        digits = re.sub(r"\D", "", str_value)
        if len(digits) <= 4:
            return "*" * len(digits)
        return "*" * (len(digits) - 4) + digits[-4:]
    
    else:  # Generic text
        if len(str_value) <= 4:
            return "*" * len(str_value)
        return str_value[:2] + "*" * (len(str_value) - 4) + str_value[-2:]


def redact_pii(
    data: dict[str, Any] | list[dict[str, Any]],
    policy: RedactionPolicy | None = None,
) -> dict[str, Any] | list[dict[str, Any]]:
    """
    Redact PII fields from CRM data.
    
    Args:
        data: Single record or list of records
        policy: Redaction policy (defaults to standard policy)
    
    Returns:
        Data with PII fields redacted
    """
    if policy is None:
        policy = RedactionPolicy.default()
    
    if isinstance(data, list):
        return [redact_pii(record, policy) for record in data]
    
    if not isinstance(data, dict):
        return data
    
    redacted = {}
    for key, value in data.items():
        if isinstance(value, dict):
            redacted[key] = redact_pii(value, policy)
        elif isinstance(value, list) and value and isinstance(value[0], dict):
            redacted[key] = [redact_pii(item, policy) for item in value]
        else:
            redacted[key] = redact_value(value, key, policy)
    
    return redacted


def redact_for_logging(data: dict[str, Any]) -> dict[str, Any]:
    """Redact data specifically for logging (full redaction)."""
    policy = RedactionPolicy(
        level=RedactionLevel.FULL,
        pii_fields=RedactionPolicy.default().pii_fields,
    )
    return redact_pii(data, policy)
