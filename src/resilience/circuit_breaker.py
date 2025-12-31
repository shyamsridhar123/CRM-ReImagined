"""
Circuit Breaker Pattern Implementation
========================================

Prevents cascading failures by opening the circuit after a threshold of failures.
Auto-recovers after a configurable timeout period.

Usage:
    breaker = CircuitBreaker(threshold=5, recovery_seconds=30)
    
    try:
        breaker.call(my_function, arg1, arg2)
    except CircuitBreakerError:
        print("Circuit is open, service unavailable")
"""

import logging
import time
from contextlib import contextmanager
from enum import Enum
from typing import Callable, Any, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


class CircuitState(str, Enum):
    """Circuit breaker states."""
    CLOSED = "closed"  # Normal operation
    OPEN = "open"      # Failing, reject requests
    HALF_OPEN = "half_open"  # Testing if service recovered


class CircuitBreakerError(Exception):
    """Raised when circuit breaker is open."""
    pass


class CircuitBreaker:
    """
    Circuit breaker for fault tolerance.
    
    Tracks failure count and opens the circuit when threshold is exceeded.
    Automatically attempts to recover after recovery_seconds.
    """
    
    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_seconds: float = 30.0,
        name: str = "default",
    ):
        """
        Initialize circuit breaker.
        
        Args:
            failure_threshold: Number of failures before opening circuit
            recovery_seconds: Seconds to wait before attempting recovery
            name: Name for logging purposes
        """
        self.failure_threshold = failure_threshold
        self.recovery_seconds = recovery_seconds
        self.name = name
        
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._last_failure_time = None
    
    @property
    def state(self) -> CircuitState:
        """Get current circuit state."""
        return self._state
    
    @property
    def is_open(self) -> bool:
        """Check if circuit is open."""
        self._check_half_open()
        return self._state == CircuitState.OPEN
    
    @property
    def failure_count(self) -> int:
        """Get current failure count."""
        return self._failure_count
    
    def _check_half_open(self):
        """
        Check if circuit should transition to half-open state.
        
        After recovery_seconds, allow one request through to test if service recovered.
        """
        if self._state == CircuitState.OPEN and self._last_failure_time:
            if (time.time() - self._last_failure_time) > self.recovery_seconds:
                logger.info(f"Circuit breaker '{self.name}' transitioning to HALF_OPEN state")
                self._state = CircuitState.HALF_OPEN
    
    def call(self, func, *args, **kwargs):
        """
        Call a function through the circuit breaker.
        
        Args:
            func: Function to call
            *args: Positional arguments for func
            **kwargs: Keyword arguments for func
        
        Returns:
            Result from func
        
        Raises:
            CircuitBreakerError: If circuit is open
            Exception: Any exception from func (and records failure)
        """
        if self.is_open:
            raise CircuitBreakerError(
                f"Circuit breaker '{self.name}' is OPEN - too many failures"
            )
        
        try:
            result = func(*args, **kwargs)
            self._on_success()
            return result
        except Exception:
            self._on_failure()
            raise
    
    @contextmanager
    def protect(self):
        """
        Context manager for circuit breaker protection.
        
        Usage:
            with breaker.protect():
                # do protected operation
                pass
        """
        if self.is_open:
            raise CircuitBreakerError(
                f"Circuit breaker '{self.name}' is OPEN - too many failures"
            )
        
        try:
            yield
            self._on_success()
        except Exception:
            self._on_failure()
            raise
    
    def _on_success(self):
        """Handle successful operation."""
        if self._state == CircuitState.HALF_OPEN:
            logger.info(f"Circuit breaker '{self.name}' recovered, closing circuit")
            self.reset()
        elif self._state == CircuitState.CLOSED:
            # Reset failure count on success
            self._failure_count = 0
    
    def _on_failure(self):
        """Handle failed operation."""
        self._failure_count += 1
        self._last_failure_time = time.time()
        
        if self._failure_count >= self.failure_threshold:
            if self._state != CircuitState.OPEN:
                logger.error(
                    f"Circuit breaker '{self.name}' OPENED after {self._failure_count} failures"
                )
                self._state = CircuitState.OPEN
        elif self._state == CircuitState.HALF_OPEN:
            # Failed during recovery attempt - go back to open
            logger.warning(f"Circuit breaker '{self.name}' failed during recovery, back to OPEN")
            self._state = CircuitState.OPEN
    
    def reset(self):
        """Reset the circuit breaker to closed state."""
        logger.info(f"Circuit breaker '{self.name}' reset to CLOSED state")
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._last_failure_time = None
    
    def __repr__(self):
        return (
            f"CircuitBreaker(name='{self.name}', state={self._state.value}, "
            f"failures={self._failure_count}/{self.failure_threshold})"
        )
