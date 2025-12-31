"""
CUGA Agent Implementation
==========================

Configurable Universal Generalist Agent for CRM read operations.

Based on specs from:
- AGENTS.md
- skills/cuga-crm-orchestration/SKILL.md
- references/cuga-prompts.md

Features:
- Reasoning modes: fast, balanced, accurate
- Grounded answers with entity citations
- PII redaction
- Disambiguation handling
- Proposed actions (not executed)
"""

import asyncio
import json
import logging
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from ..tools.database import get_db_tools, QueryResult
from ..tools.redaction import redact_pii
from ..config import load_config

logger = logging.getLogger(__name__)


class ReasoningMode(str, Enum):
    """CUGA reasoning modes."""
    FAST = "fast"        # Simple lookups
    BALANCED = "balanced"  # Complex queries
    ACCURATE = "accurate"  # Deep analysis


@dataclass
class CitedEntity:
    """An entity cited in the response."""
    entity_type: str
    entity_id: str
    name: str
    
    def to_dict(self) -> dict:
        return {
            "type": self.entity_type,
            "id": self.entity_id,
            "name": self.name,
        }


@dataclass
class ProposedAction:
    """An action suggested but not executed."""
    action: str
    entity_type: str
    entity_id: Optional[str] = None
    details: dict = field(default_factory=dict)
    
    def to_dict(self) -> dict:
        return {
            "action": self.action,
            "entity": self.entity_type,
            "id": self.entity_id,
            "details": self.details,
        }


@dataclass
class CUGAResponse:
    """Structured response from CUGA agent."""
    grounded_answer: str
    cited_entities: list[CitedEntity] = field(default_factory=list)
    proposed_actions: list[ProposedAction] = field(default_factory=list)
    confidence: float = 1.0
    sql_executed: Optional[str] = None
    disambiguation_needed: bool = False
    disambiguation_options: list[dict] = field(default_factory=list)
    error: Optional[str] = None
    
    def to_dict(self) -> dict:
        return {
            "grounded_answer": self.grounded_answer,
            "cited_entities": [e.to_dict() for e in self.cited_entities],
            "proposed_actions": [a.to_dict() for a in self.proposed_actions],
            "confidence": self.confidence,
            "sql_executed": self.sql_executed,
            "disambiguation_needed": self.disambiguation_needed,
            "disambiguation_options": self.disambiguation_options,
            "error": self.error,
        }


class CUGAAgent:
    """
    CUGA Agent for CRM read operations.
    
    Usage:
        cuga = CUGAAgent(mode="balanced")
        response = await cuga.process("Tell me about Acme Corp")
    """
    
    def __init__(
        self,
        mode: ReasoningMode | str = ReasoningMode.BALANCED,
        redaction_level: str = "medium",
        max_results: int = 50,
    ):
        self.mode = ReasoningMode(mode) if isinstance(mode, str) else mode
        self.redaction_level = redaction_level
        self.max_results = max_results
        self._config = load_config()
        self._db = None
    
    async def _get_db(self):
        """Lazy-load database tools."""
        if self._db is None:
            self._db = await get_db_tools()
        return self._db
    
    async def process(
        self,
        query: str,
        entity_hints: dict[str, Any] = None,
        allowed_tables: list[str] = None,
        skill_prompt: str = None,
    ) -> CUGAResponse:
        """
        Process a natural language query.
        
        Args:
            query: User's natural language question
            entity_hints: Hints for entity resolution (name, id, time_range)
            allowed_tables: Restrict which tables can be queried
            skill_prompt: Skill content to guide agent behavior
        
        Returns:
            CUGAResponse with grounded answer and citations
        """
        logger.info(f"CUGA processing [{self.mode.value}]: {query[:50]}...")
        if skill_prompt:
            logger.debug(f"CUGA using skill prompt ({len(skill_prompt)} chars)")
        
        try:
            # Step 1: Parse intent (skill_prompt could influence this in future LLM integration)
            intent = self._parse_intent(query)
            
            # Step 2: Resolve entities
            resolution = await self._resolve_entities(query, entity_hints)
            
            # Step 3: Check for disambiguation
            if resolution.get("ambiguous"):
                return self._create_disambiguation_response(resolution)
            
            # Step 4: Execute query
            result = await self._execute_query(
                intent=intent,
                resolution=resolution,
                allowed_tables=allowed_tables,
            )
            
            # Step 5: Build grounded response
            response = self._build_response(query, intent, result)
            
            return response
            
        except Exception as e:
            logger.error(f"CUGA error: {e}")
            return CUGAResponse(
                grounded_answer=f"I encountered an error processing your request: {str(e)}",
                error=str(e),
                confidence=0.0,
            )
    
    def _parse_intent(self, query: str) -> dict[str, Any]:
        """Parse the user query to determine intent."""
        query_lower = query.lower()
        
        # Intent patterns
        intent = {
            "type": "general_query",
            "entity_type": None,
            "action_implied": False,
            "time_scope": None,
        }
        
        # Entity type detection
        entity_patterns = {
            "account": r"\b(account|company|organization|customer)\b",
            "contact": r"\b(contact|person|who|someone)\b",
            "opportunity": r"\b(opportunity|deal|opp|pipeline)\b",
            "lead": r"\b(lead|prospect)\b",
            "quote": r"\b(quote|quotation|pricing)\b",
            "activity": r"\b(activity|activities|call|email|meeting|task)\b",
            "case": r"\b(case|ticket|issue|support)\b",
        }
        
        for entity_type, pattern in entity_patterns.items():
            if re.search(pattern, query_lower):
                intent["entity_type"] = entity_type
                break
        
        # Intent type detection
        if re.search(r"\b(list|show|get|find|search|what|which)\b", query_lower):
            intent["type"] = "lookup"
        elif re.search(r"\b(how many|count|total|sum)\b", query_lower):
            intent["type"] = "aggregate"
        elif re.search(r"\b(summarize|summary|overview|report)\b", query_lower):
            intent["type"] = "summarize"
        elif re.search(r"\b(compare|vs|versus|between)\b", query_lower):
            intent["type"] = "compare"
        elif re.search(r"\b(forecast|predict|expect)\b", query_lower):
            intent["type"] = "forecast"
        
        # Time scope detection
        if re.search(r"\b(today|this week|this month|this quarter|this year)\b", query_lower):
            intent["time_scope"] = self._extract_time_scope(query_lower)
        elif re.search(r"\b(closing|due|expir)\b", query_lower):
            intent["time_scope"] = "current_period"
        
        # Action implied (suggest but don't execute)
        if re.search(r"\b(update|change|set|move|create|add|draft|send)\b", query_lower):
            intent["action_implied"] = True
        
        return intent
    
    def _extract_time_scope(self, query: str) -> str:
        """Extract time scope from query."""
        if "today" in query:
            return "today"
        elif "this week" in query:
            return "this_week"
        elif "this month" in query:
            return "this_month"
        elif "this quarter" in query:
            return "this_quarter"
        elif "this year" in query:
            return "this_year"
        return None
    
    async def _resolve_entities(
        self,
        query: str,
        hints: dict[str, Any] = None,
    ) -> dict[str, Any]:
        """Resolve entity references in the query."""
        db = await self._get_db()
        resolution = {
            "entities": [],
            "ambiguous": False,
            "filters": {},
        }
        
        # Extract potential entity names using simple patterns
        # Look for quoted strings or capitalized words
        quoted = re.findall(r'"([^"]+)"|\'([^\']+)\'', query)
        names = [q[0] or q[1] for q in quoted]
        
        # Also look for capitalized phrases (potential company names)
        caps = re.findall(r'\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)*)\b', query)
        names.extend([c for c in caps if c.lower() not in ("the", "what", "show", "tell", "get")])
        
        # Apply hints
        if hints:
            if hints.get("account_name"):
                names.append(hints["account_name"])
            if hints.get("account_id"):
                resolution["filters"]["account_id"] = hints["account_id"]
            if hints.get("contact_name"):
                names.append(hints["contact_name"])
        
        # Search for each name
        for name in names[:3]:  # Limit to first 3 to avoid too many queries
            if len(name) < 2:
                continue
                
            # Search accounts
            try:
                result = await db.search_entities(
                    entity_type="accounts",
                    search_term=name,
                    search_columns=["account_name"],
                    limit=5,
                )
                
                if result.row_count == 1:
                    # Exact match
                    account = result.rows[0]
                    resolution["entities"].append({
                        "type": "account",
                        "id": str(account.get("account_id")),
                        "name": account.get("account_name"),
                    })
                    resolution["filters"]["account_id"] = str(account.get("account_id"))
                elif result.row_count > 1:
                    # Ambiguous
                    resolution["ambiguous"] = True
                    resolution["options"] = [
                        {
                            "type": "account",
                            "id": str(r.get("account_id")),
                            "name": r.get("account_name"),
                            "industry": r.get("industry"),
                            "status": r.get("status"),
                        }
                        for r in result.rows[:5]
                    ]
                    return resolution
            except Exception as e:
                logger.warning(f"Entity search failed: {e}")
        
        return resolution
    
    def _create_disambiguation_response(self, resolution: dict) -> CUGAResponse:
        """Create a response asking for disambiguation."""
        options = resolution.get("options", [])
        
        lines = ["I found multiple matches:"]
        for i, opt in enumerate(options, 1):
            name = opt.get("name", "Unknown")
            entity_id = opt.get("id", "")
            extra = []
            if opt.get("industry"):
                extra.append(opt["industry"])
            if opt.get("status"):
                extra.append(opt["status"])
            extra_str = f" - {', '.join(extra)}" if extra else ""
            lines.append(f"{i}. {name} (id: {entity_id}){extra_str}")
        
        lines.append("\nWhich one did you mean?")
        
        return CUGAResponse(
            grounded_answer="\n".join(lines),
            disambiguation_needed=True,
            disambiguation_options=options,
            confidence=0.5,
        )
    
    async def _execute_query(
        self,
        intent: dict[str, Any],
        resolution: dict[str, Any],
        allowed_tables: list[str] = None,
    ) -> dict[str, Any]:
        """Execute the appropriate database query."""
        db = await self._get_db()
        entity_type = intent.get("entity_type")
        filters = resolution.get("filters", {})
        
        # Determine which table to query
        table_map = {
            "account": "accounts",
            "contact": "contacts",
            "opportunity": "opportunities",
            "lead": "leads",
            "quote": "quotes",
            "activity": "activities",
            "case": "cases",
        }
        
        table = table_map.get(entity_type)
        
        # If no specific entity type, use allowed_tables hint
        if not table and allowed_tables:
            # Use the first allowed table as the primary query target
            table = allowed_tables[0]
        
        # If still no table, try to infer from filters
        if not table and filters.get("account_id"):
            # Default to opportunities for an account
            table = "opportunities"
        
        if not table:
            table = "accounts"  # Default
        
        # Check allowed tables
        if allowed_tables and table not in allowed_tables:
            return {"error": f"Table '{table}' not in allowed tables"}
        
        # Add time filters based on scope
        time_scope = intent.get("time_scope")
        if time_scope and table == "opportunities":
            from datetime import datetime, timedelta
            today = datetime.now().date()
            
            if time_scope == "this_month":
                # Current month
                start = today.replace(day=1)
                if today.month == 12:
                    end = today.replace(year=today.year + 1, month=1, day=1) - timedelta(days=1)
                else:
                    end = today.replace(month=today.month + 1, day=1) - timedelta(days=1)
                # We'd need date range filter - for now skip
        
        # Execute query based on intent type
        if intent["type"] == "aggregate":
            # Count query
            result = await db.fetch_entities(
                entity_type=table,
                filters=filters if filters else None,
                limit=1000,  # Get all for counting
            )
            return {
                "type": "aggregate",
                "table": table,
                "count": result.row_count,
                "rows": result.rows[:10],  # Sample
            }
        else:
            # Standard lookup
            result = await db.fetch_entities(
                entity_type=table,
                filters=filters if filters else None,
                limit=self.max_results,
            )
            return {
                "type": "lookup",
                "table": table,
                "rows": result.rows,
                "count": result.row_count,
                "columns": result.columns,
                "sql": f"SELECT * FROM {table} WHERE ... LIMIT {self.max_results}",
            }
    
    def _build_response(
        self,
        query: str,
        intent: dict[str, Any],
        result: dict[str, Any],
    ) -> CUGAResponse:
        """Build the grounded response with citations."""
        if result.get("error"):
            return CUGAResponse(
                grounded_answer=f"Error: {result['error']}",
                error=result["error"],
                confidence=0.0,
            )
        
        rows = result.get("rows", [])
        table = result.get("table", "entities")
        count = result.get("count", 0)
        
        # Build cited entities
        cited = []
        id_field = self._get_id_field(table)
        name_field = self._get_name_field(table)
        
        for row in rows[:10]:  # Limit citations
            entity_id = str(row.get(id_field, ""))
            name = row.get(name_field, "Unknown")
            if entity_id:
                cited.append(CitedEntity(
                    entity_type=table.rstrip("s"),  # accounts -> account
                    entity_id=entity_id,
                    name=name,
                ))
        
        # Apply PII redaction to rows
        redacted_rows = [self._redact_row(row) for row in rows]
        
        # Generate grounded answer
        if count == 0:
            answer = f"I couldn't find any {table} matching your query."
        elif intent["type"] == "aggregate":
            answer = f"Found {count} {table}."
            if rows:
                answer += f" Here are some examples:\n"
                for row in redacted_rows[:5]:
                    name = row.get(name_field, "Unknown")
                    eid = row.get(id_field, "")
                    answer += f"  • {name} (id: {eid})\n"
        else:
            if count == 1:
                row = redacted_rows[0]
                answer = self._format_single_entity(table, row)
            else:
                answer = f"Found {count} {table}:\n"
                for row in redacted_rows[:10]:
                    answer += self._format_entity_line(table, row) + "\n"
                if count > 10:
                    answer += f"\n... and {count - 10} more."
        
        # Check for proposed actions
        proposed = []
        if intent.get("action_implied"):
            proposed.append(ProposedAction(
                action="suggest",
                entity_type=table.rstrip("s"),
                details={"note": "Action suggested but not executed. Use Lightning agent to execute writes."},
            ))
        
        return CUGAResponse(
            grounded_answer=answer,
            cited_entities=cited,
            proposed_actions=proposed,
            confidence=0.9 if count > 0 else 0.5,
            sql_executed=result.get("sql"),
        )
    
    def _get_id_field(self, table: str) -> str:
        """Get the ID field name for a table."""
        return {
            "accounts": "account_id",
            "contacts": "contact_id",
            "opportunities": "opportunity_id",
            "leads": "lead_id",
            "quotes": "quote_id",
            "activities": "activity_id",
            "cases": "case_id",
        }.get(table, "id")
    
    def _get_name_field(self, table: str) -> str:
        """Get the name field for a table."""
        return {
            "accounts": "account_name",
            "contacts": "last_name",
            "opportunities": "opportunity_name",
            "leads": "company_name",
            "quotes": "quote_name",
            "activities": "subject",
            "cases": "subject",
        }.get(table, "name")
    
    def _redact_row(self, row: dict) -> dict:
        """Apply PII redaction to a row using the redaction module."""
        return redact_pii(row)
    
    def _format_single_entity(self, table: str, row: dict) -> str:
        """Format a single entity for display."""
        id_field = self._get_id_field(table)
        name_field = self._get_name_field(table)
        
        name = row.get(name_field, "Unknown")
        eid = row.get(id_field, "")
        
        lines = [f"**{name}** (id: {eid})"]
        
        # Add relevant fields based on table
        if table == "accounts":
            if row.get("industry"):
                lines.append(f"  Industry: {row['industry']}")
            if row.get("status"):
                lines.append(f"  Status: {row['status']}")
            if row.get("website"):
                lines.append(f"  Website: {row['website']}")
            if row.get("annual_revenue"):
                lines.append(f"  Annual Revenue: ${row['annual_revenue']:,.0f}")
        elif table == "opportunities":
            if row.get("stage"):
                lines.append(f"  Stage: {row['stage']}")
            if row.get("amount"):
                lines.append(f"  Amount: ${row['amount']:,.0f}")
            if row.get("close_date"):
                lines.append(f"  Close Date: {row['close_date']}")
            if row.get("probability"):
                lines.append(f"  Probability: {row['probability']}%")
        elif table == "contacts":
            full_name = f"{row.get('first_name', '')} {row.get('last_name', '')}".strip()
            lines[0] = f"**{full_name}** (id: {eid})"
            if row.get("title"):
                lines.append(f"  Title: {row['title']}")
            if row.get("email"):
                lines.append(f"  Email: {row['email']}")
        elif table == "leads":
            full_name = f"{row.get('first_name', '')} {row.get('last_name', '')}".strip()
            lines[0] = f"**{full_name}** at {row.get('company_name', 'Unknown')} (id: {eid})"
            if row.get("lead_status"):
                lines.append(f"  Status: {row['lead_status']}")
            if row.get("lead_source"):
                lines.append(f"  Source: {row['lead_source']}")
        
        return "\n".join(lines)
    
    def _format_entity_line(self, table: str, row: dict) -> str:
        """Format an entity as a single line."""
        id_field = self._get_id_field(table)
        name_field = self._get_name_field(table)
        
        name = row.get(name_field, "Unknown")
        eid = row.get(id_field, "")
        
        extra = []
        if table == "opportunities":
            if row.get("amount"):
                extra.append(f"${row['amount']:,.0f}")
            if row.get("stage"):
                extra.append(row["stage"])
        elif table == "accounts":
            if row.get("industry"):
                extra.append(row["industry"])
            if row.get("status"):
                extra.append(row["status"])
        elif table == "contacts":
            name = f"{row.get('first_name', '')} {row.get('last_name', '')}".strip()
            if row.get("title"):
                extra.append(row["title"])
        elif table == "leads":
            name = f"{row.get('first_name', '')} {row.get('last_name', '')}".strip()
            if row.get("company_name"):
                extra.append(row["company_name"])
            if row.get("lead_status"):
                extra.append(row["lead_status"])
        
        extra_str = f" ({', '.join(extra)})" if extra else ""
        return f"  • {name}{extra_str} [id: {eid}]"


# Singleton
_cuga_agent: Optional[CUGAAgent] = None


def get_cuga_agent(mode: str = "balanced") -> CUGAAgent:
    """Get or create CUGA agent singleton."""
    global _cuga_agent
    if _cuga_agent is None:
        config = load_config()
        _cuga_agent = CUGAAgent(
            mode=config.cuga.mode,
            redaction_level="medium",
        )
    return _cuga_agent
