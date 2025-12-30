# Circuit Breaker Configuration

Trip thresholds and recovery policies for the Agentic CRM system.

## Circuit Breaker States

```
CLOSED ──(failures >= threshold)──> OPEN
   ↑                                   │
   │                                   │
   └──(success after half-open)────────┘
                                       │
HALF_OPEN <──(timeout elapsed)─────────┘
```

## Breaker Configurations

### Database Connection Breaker
```yaml
name: db_connection
failure_threshold: 5          # Failures before opening
success_threshold: 2          # Successes to close from half-open
timeout_seconds: 30           # Time before half-open attempt
failure_window_seconds: 60    # Window for counting failures

triggers:
  - connection_timeout
  - connection_refused
  - too_many_connections

actions:
  on_open:
    - log_alert: "DB circuit breaker OPEN"
    - notify: ops-channel
  on_half_open:
    - log_info: "DB circuit breaker testing recovery"
  on_close:
    - log_info: "DB circuit breaker recovered"
```

### CUGA Agent Breaker
```yaml
name: cuga_agent
failure_threshold: 3
success_threshold: 1
timeout_seconds: 60
failure_window_seconds: 120

triggers:
  - timeout (> 30s)
  - rate_limit_exceeded
  - internal_error

actions:
  on_open:
    - log_alert: "CUGA agent circuit breaker OPEN"
    - fallback: return_cached_or_error
```

### Lightning Agent Breaker
```yaml
name: lightning_agent
failure_threshold: 2          # Lower threshold for write operations
success_threshold: 2
timeout_seconds: 120          # Longer timeout for write recovery
failure_window_seconds: 180

triggers:
  - timeout (> 60s)
  - validation_service_unavailable
  - repeated_constraint_violations

actions:
  on_open:
    - log_alert: "Lightning agent circuit breaker OPEN - WRITES DISABLED"
    - enable_read_only_mode: true
    - notify: ops-channel-urgent
```

### External API Breaker
```yaml
name: external_api
failure_threshold: 5
success_threshold: 3
timeout_seconds: 45
failure_window_seconds: 90

triggers:
  - http_5xx
  - connection_timeout
  - rate_limit (429)
```

## Global Overrides

### Emergency Read-Only Mode
```yaml
read_only_mode:
  enabled: false              # Manual toggle
  auto_enable_on:
    - lightning_agent.state == OPEN
    - db_connection.consecutive_failures >= 10
  
  behavior:
    - block_all_writes: true
    - allow_reads: true
    - return_message: "System is in read-only mode. Write operations temporarily unavailable."
```

### Kill Switch
```yaml
kill_switch:
  enabled: false              # Manual toggle only
  
  behavior:
    - block_all_operations: true
    - return_message: "System is under maintenance."
```

## Metrics & Alerts

### Metrics to Track
```python
CIRCUIT_BREAKER_METRICS = [
    "circuit_breaker_state",           # 0=closed, 1=open, 2=half_open
    "circuit_breaker_failures_total",
    "circuit_breaker_successes_total",
    "circuit_breaker_state_changes",
    "circuit_breaker_rejected_requests",
]
```

### Alert Thresholds
| Metric | Warning | Critical |
|--------|---------|----------|
| Any breaker OPEN | Immediate | - |
| db_connection failures in 5min | > 3 | > 5 |
| lightning_agent failures in 10min | > 1 | > 2 |
| rejected_requests in 1min | > 10 | > 50 |

## Recovery Procedures

### Automated Recovery
1. Breaker opens → start timeout timer
2. After timeout → transition to HALF_OPEN
3. Allow single test request
4. Success → close breaker, resume normal
5. Failure → reopen breaker, restart timer

### Manual Recovery
```bash
# Check breaker status
python -m scripts.circuit_breaker status

# Force close a breaker (use with caution)
python -m scripts.circuit_breaker reset --name db_connection

# Enable/disable read-only mode
python -m scripts.circuit_breaker read-only --enable
python -m scripts.circuit_breaker read-only --disable
```

## Implementation Pattern

```python
from functools import wraps
from datetime import datetime, timedelta

class CircuitBreaker:
    def __init__(self, name: str, config: dict):
        self.name = name
        self.config = config
        self.state = "CLOSED"
        self.failures = 0
        self.last_failure_time = None
        self.last_state_change = datetime.now()
    
    def __call__(self, func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            if self.state == "OPEN":
                if self._should_attempt_reset():
                    self.state = "HALF_OPEN"
                else:
                    raise CircuitOpenError(self.name)
            
            try:
                result = await func(*args, **kwargs)
                self._record_success()
                return result
            except Exception as e:
                self._record_failure(e)
                raise
        
        return wrapper
```
