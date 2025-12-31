"""
Skill Loader - Load SKILL.md files as agent prompts.
"""

import os
from pathlib import Path
from functools import lru_cache

SKILLS_DIR = Path(__file__).parent.parent.parent / "skills"


@lru_cache(maxsize=20)
def load_skill(skill_name: str) -> str:
    """Load a skill's SKILL.md content as a prompt string."""
    skill_path = SKILLS_DIR / skill_name / "SKILL.md"
    if not skill_path.exists():
        return ""
    return skill_path.read_text()


def get_skill_for_operation(operation: str, entity: str) -> tuple[str, str]:
    """
    Determine which skill to use based on operation and entity.
    Returns (skill_name, skill_content).
    """
    # Write operations
    if operation in ("create", "update", "delete", "bulk_update"):
        if entity == "lead" and operation == "update":
            # Check if it's a conversion
            return "lead-conversion", load_skill("lead-conversion")
        if entity == "quote":
            return "quote-builder", load_skill("quote-builder")
        return "lightning-crm-ops", load_skill("lightning-crm-ops")
    
    # Read operations
    if operation in ("read", "search", "summarize", "list"):
        return "crm-context-retrieval", load_skill("crm-context-retrieval")
    
    # Default to context retrieval for unknown
    return "crm-context-retrieval", load_skill("crm-context-retrieval")


def get_all_skills() -> dict[str, str]:
    """Load all skills into a dict."""
    skills = {}
    if SKILLS_DIR.exists():
        for skill_dir in SKILLS_DIR.iterdir():
            if skill_dir.is_dir():
                skill_file = skill_dir / "SKILL.md"
                if skill_file.exists():
                    skills[skill_dir.name] = skill_file.read_text()
    return skills
