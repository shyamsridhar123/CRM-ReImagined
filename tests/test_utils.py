"""
Tests for utility functions.
"""

import pytest
from src.utils import (
    pluralize_entity,
    singularize_entity,
    get_id_column,
    get_name_column,
    extract_uuid,
    sanitize_identifier,
)


class TestPluralizeEntity:
    """Tests for pluralize_entity function."""
    
    def test_regular_pluralization(self):
        """Test standard pluralization rules."""
        assert pluralize_entity("account") == "accounts"
        assert pluralize_entity("contact") == "contacts"
        assert pluralize_entity("lead") == "leads"
    
    def test_irregular_pluralization(self):
        """Test irregular plural forms."""
        assert pluralize_entity("opportunity") == "opportunities"
        assert pluralize_entity("activity") == "activities"
        assert pluralize_entity("company") == "companies"
    
    def test_already_plural(self):
        """Test that already plural words are not changed."""
        assert pluralize_entity("accounts") == "accounts"
        assert pluralize_entity("opportunities") == "opportunities"
    
    def test_empty_string(self):
        """Test empty string handling."""
        assert pluralize_entity("") == ""


class TestSingularizeEntity:
    """Tests for singularize_entity function."""
    
    def test_regular_singularization(self):
        """Test standard singularization rules."""
        assert singularize_entity("accounts") == "account"
        assert singularize_entity("contacts") == "contact"
    
    def test_irregular_singularization(self):
        """Test irregular singular forms."""
        assert singularize_entity("opportunities") == "opportunity"
        assert singularize_entity("activities") == "activity"


class TestExtractUuid:
    """Tests for extract_uuid function."""
    
    def test_valid_uuid(self):
        """Test extraction of valid UUIDs."""
        uuid_str = "550e8400-e29b-41d4-a716-446655440000"
        text = f"The account ID is {uuid_str}"
        assert extract_uuid(text) == uuid_str
    
    def test_no_uuid(self):
        """Test text without UUID."""
        assert extract_uuid("No UUID here") is None


class TestSanitizeIdentifier:
    """Tests for sanitize_identifier function."""
    
    def test_valid_identifiers(self):
        """Test valid SQL identifiers."""
        assert sanitize_identifier("account_name") == "account_name"
        assert sanitize_identifier("_private") == "_private"
    
    def test_invalid_identifiers(self):
        """Test invalid SQL identifiers."""
        with pytest.raises(ValueError):
            sanitize_identifier("123field")
        
        with pytest.raises(ValueError):
            sanitize_identifier("")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
