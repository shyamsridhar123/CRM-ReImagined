"""
Resilience patterns for the CRM system.

Contains circuit breaker, retry, and other fault tolerance patterns.
"""

from .circuit_breaker import CircuitBreaker, CircuitBreakerError

__all__ = ["CircuitBreaker", "CircuitBreakerError"]
