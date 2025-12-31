# CRM Tests

## Running Tests

### Install Test Dependencies

```bash
pip install pytest pytest-asyncio pytest-cov
```

### Run All Tests

```bash
pytest tests/ -v
```

### Run Specific Test Files

```bash
pytest tests/test_utils.py -v
```

### Run Tests with Coverage

```bash
pytest tests/ --cov=src --cov-report=html
```

Then open `htmlcov/index.html` in your browser to see the coverage report.

### Run Tests in Watch Mode (requires pytest-watch)

```bash
pip install pytest-watch
ptw tests/
```

## Test Structure

- `tests/test_utils.py` - Tests for utility functions (pluralization, UUIDs, etc.)
- `tests/test_circuit_breaker.py` - Tests for circuit breaker resilience pattern
- `tests/test_state.py` - Tests for CRM state management and agent routing

## Writing New Tests

Follow the existing patterns:

1. Create test files named `test_*.py`
2. Use classes to group related tests
3. Use descriptive test names starting with `test_`
4. Add docstrings explaining what each test validates

Example:

```python
class TestMyFeature:
    """Tests for my feature."""
    
    def test_basic_functionality(self):
        """Test that the basic feature works correctly."""
        result = my_function()
        assert result == expected_value
```

## Test Coverage Goals

- **Utilities**: 90%+ coverage
- **Resilience patterns**: 85%+ coverage  
- **State management**: 80%+ coverage
- **Agents**: 70%+ coverage (complex async logic)
- **Database tools**: 60%+ coverage (requires DB fixture)

## Continuous Integration

Tests are automatically run on every PR via GitHub Actions.
