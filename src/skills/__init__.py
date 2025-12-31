"""
CRM Skills Loader
==================

Skills are SKILL.md files in the skills/ directory.
They are loaded as prompts and injected into agent system prompts.
"""

from .loader import (
    load_skill,
    get_skill_for_operation,
    get_all_skills,
)

__all__ = [
    "load_skill",
    "get_skill_for_operation",
    "get_all_skills",
]
