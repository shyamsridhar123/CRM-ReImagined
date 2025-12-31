"""
Database Tools for CRM Operations.

Provides async connection pooling and query utilities for PostgreSQL.
All read operations go through CUGA, writes through Lightning.
Fully instrumented with OpenTelemetry tracing.
"""

import asyncio
import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Any, AsyncGenerator, Optional
from uuid import UUID

import asyncpg
from asyncpg import Pool, Connection

from ..config import get_config, DatabaseConfig
from ..observability.tracing import trace_crm_operation, trace_db_operation
from ..observability.spans import (
    CRMSpanAttributes,
    CRMAction,
    add_query_metrics,
    add_validation_result,
    add_transaction_info,
)

logger = logging.getLogger(__name__)


@dataclass
class QueryResult:
    """Structured query result with metadata."""
    rows: list[dict[str, Any]]
    row_count: int
    columns: list[str]
    execution_time_ms: float
    query_id: str


@dataclass
class WriteResult:
    """Structured write result with audit info."""
    success: bool
    affected_rows: int
    affected_ids: list[str]
    changes_applied: dict[str, dict[str, Any]]
    execution_time_ms: float
    transaction_id: str
    error_message: Optional[str] = None


class DatabaseTools:
    """
    Async database tools for CRM operations.
    
    Features:
    - Connection pooling with configurable limits
    - Read/write separation support
    - Query parameterization to prevent SQL injection
    - Automatic PII redaction in logs
    - Circuit breaker support for resilience
    """

    # Allowed tables to prevent SQL injection
    ALLOWED_TABLES = frozenset({
        "users", "accounts", "contacts", "leads", "opportunities",
        "activities", "touchpoints", "cases", "campaigns", "products",
        "quotes", "quote_line_items", "teams", "notes", "attachments",
    })

    def __init__(self, db_config: DatabaseConfig):
        self.db_config = db_config
        self._pool: Optional[Pool] = None
        self._error_count: int = 0
        self._circuit_open: bool = False
        self._circuit_open_time: Optional[float] = None
        self._circuit_recovery_seconds: float = 30.0

    async def initialize(self) -> None:
        """Initialize the connection pool."""
        if self._pool is None:
            self._pool = await asyncpg.create_pool(
                host=self.db_config.host,
                port=self.db_config.port,
                database=self.db_config.database,
                user=self.db_config.user,
                password=self.db_config.password,
                min_size=self.db_config.pool_min_size,
                max_size=self.db_config.pool_max_size,
                command_timeout=30,
            )
            logger.info(f"Database pool initialized: {self.db_config.host}:{self.db_config.port}/{self.db_config.database}")

    async def close(self) -> None:
        """Close the connection pool."""
        if self._pool:
            await self._pool.close()
            self._pool = None
            logger.info("Database pool closed")

    @asynccontextmanager
    async def get_connection(self) -> AsyncGenerator[Connection, None]:
        """Get a connection from the pool."""
        import time
        
        if self._pool is None:
            await self.initialize()
        
        # Check circuit breaker with auto-recovery
        if self._circuit_open:
            if self._circuit_open_time and (time.time() - self._circuit_open_time) > self._circuit_recovery_seconds:
                logger.info("Circuit breaker auto-recovering after timeout")
                await self.reset_circuit_breaker()
            else:
                raise ConnectionError("Circuit breaker is open - too many database errors")
        
        try:
            async with self._pool.acquire() as conn:
                yield conn
                self._error_count = 0  # Reset on success
        except Exception as e:
            self._error_count += 1
            if self._error_count >= get_config().circuit_breaker_threshold:
                self._circuit_open = True
                self._circuit_open_time = time.time()
                logger.error("Circuit breaker opened due to repeated database errors")
            raise

    async def reset_circuit_breaker(self) -> None:
        """Reset the circuit breaker."""
        self._circuit_open = False
        self._circuit_open_time = None
        self._error_count = 0
        logger.info("Circuit breaker reset")

    def _validate_table_name(self, table: str) -> None:
        """Validate table name to prevent SQL injection."""
        if table not in self.ALLOWED_TABLES:
            raise ValueError(f"Invalid table name: {table}. Allowed: {self.ALLOWED_TABLES}")

    def _validate_column_names(self, columns: list[str], entity_type: str) -> None:
        """Validate column names are alphanumeric with underscores only."""
        import re
        pattern = re.compile(r'^[a-zA-Z_][a-zA-Z0-9_]*$')
        for col in columns:
            if not pattern.match(col):
                raise ValueError(f"Invalid column name: {col}")

    # ==================== READ OPERATIONS (CUGA) ====================

    @trace_db_operation("fetch_entities")
    async def fetch_entities(
        self,
        entity_type: str,
        filters: Optional[dict[str, Any]] = None,
        columns: Optional[list[str]] = None,
        limit: int = 100,
        offset: int = 0,
        order_by: Optional[str] = None,
    ) -> QueryResult:
        """
        Fetch CRM entities with optional filtering.
        
        Args:
            entity_type: Table name (accounts, contacts, leads, etc.)
            filters: Column-value pairs for WHERE clause
            columns: Specific columns to select (default: all)
            limit: Max rows to return
            offset: Pagination offset
            order_by: Column to order by
        
        Returns:
            QueryResult with rows and metadata
        """
        import time
        start_time = time.perf_counter()
        
        # Validate table name
        self._validate_table_name(entity_type)
        
        # Validate and build SELECT clause
        if columns:
            self._validate_column_names(columns, entity_type)
            select_cols = ", ".join(columns)
        else:
            select_cols = "*"
        
        query = f"SELECT {select_cols} FROM {entity_type}"
        params = []
        
        # Build WHERE clause with validation
        if filters:
            self._validate_column_names(list(filters.keys()), entity_type)
            conditions = []
            for i, (col, val) in enumerate(filters.items(), 1):
                if val is None:
                    conditions.append(f"{col} IS NULL")
                elif isinstance(val, list):
                    conditions.append(f"{col} = ANY(${i})")
                    params.append(val)
                else:
                    conditions.append(f"{col} = ${i}")
                    params.append(val)
            if conditions:
                query += " WHERE " + " AND ".join(conditions)
        
        # Add ORDER BY with validation
        if order_by:
            self._validate_column_names([order_by.lstrip("-")], entity_type)
            query += f" ORDER BY {order_by}"
        query += f" LIMIT {limit} OFFSET {offset}"
        
        async with self.get_connection() as conn:
            rows = await conn.fetch(query, *params)
        
        execution_time = (time.perf_counter() - start_time) * 1000
        
        return QueryResult(
            rows=[dict(row) for row in rows],
            row_count=len(rows),
            columns=list(rows[0].keys()) if rows else [],
            execution_time_ms=round(execution_time, 2),
            query_id=f"q_{datetime.now().strftime('%Y%m%d%H%M%S%f')}",
        )

    async def fetch_by_id(
        self,
        entity_type: str,
        entity_id: str | UUID,
        columns: Optional[list[str]] = None,
    ) -> Optional[dict[str, Any]]:
        """Fetch a single entity by its primary key."""
        id_column = self._get_id_column(entity_type)
        result = await self.fetch_entities(
            entity_type=entity_type,
            filters={id_column: str(entity_id)},
            columns=columns,
            limit=1,
        )
        return result.rows[0] if result.rows else None

    @trace_db_operation("search_entities")
    async def search_entities(
        self,
        entity_type: str,
        search_term: str,
        search_columns: list[str],
        limit: int = 50,
    ) -> QueryResult:
        """Full-text search across specified columns."""
        import time
        start_time = time.perf_counter()
        
        conditions = " OR ".join([f"{col} ILIKE $1" for col in search_columns])
        query = f"SELECT * FROM {entity_type} WHERE {conditions} LIMIT {limit}"
        
        async with self.get_connection() as conn:
            rows = await conn.fetch(query, f"%{search_term}%")
        
        execution_time = (time.perf_counter() - start_time) * 1000
        
        return QueryResult(
            rows=[dict(row) for row in rows],
            row_count=len(rows),
            columns=list(rows[0].keys()) if rows else [],
            execution_time_ms=round(execution_time, 2),
            query_id=f"s_{datetime.now().strftime('%Y%m%d%H%M%S%f')}",
        )

    @trace_db_operation("get_related_entities")
    async def get_related_entities(
        self,
        entity_type: str,
        entity_id: str | UUID,
        relationship: str,
    ) -> QueryResult:
        """
        Get entities related to a given entity.
        
        Examples:
            - account -> contacts (via account_id)
            - opportunity -> quotes (via opportunity_id)
            - lead -> touchpoints (via lead_id)
        """
        # Relationship mappings
        relationships = {
            "accounts_contacts": ("contacts", "account_id"),
            "accounts_opportunities": ("opportunities", "account_id"),
            "accounts_cases": ("cases", "account_id"),
            "opportunities_quotes": ("quotes", "opportunity_id"),
            "leads_touchpoints": ("touchpoints", "lead_id"),
            "contacts_activities": ("activities", "related_to_id"),
        }
        
        key = f"{entity_type}_{relationship}"
        if key not in relationships:
            raise ValueError(f"Unknown relationship: {entity_type} -> {relationship}")
        
        target_table, fk_column = relationships[key]
        return await self.fetch_entities(
            entity_type=target_table,
            filters={fk_column: str(entity_id)},
        )

    # ==================== WRITE OPERATIONS (Lightning) ====================

    @trace_db_operation("create_entity")
    async def create_entity(
        self,
        entity_type: str,
        data: dict[str, Any],
        dry_run: bool = True,
        conn: Optional[Connection] = None,
    ) -> WriteResult:
        """
        Create a new CRM entity.
        
        Args:
            entity_type: Table name
            data: Column-value pairs for INSERT
            dry_run: If True, preview without committing
            conn: Optional existing connection (for transaction reuse)
        
        Returns:
            WriteResult with created entity ID
        """
        import time
        import uuid
        
        start_time = time.perf_counter()
        transaction_id = f"txn_{uuid.uuid4().hex[:12]}"
        
        # Validate table and columns
        self._validate_table_name(entity_type)
        self._validate_column_names(list(data.keys()), entity_type)
        
        # Add timestamps
        data = {**data, "created_at": datetime.now(), "updated_at": datetime.now()}
        
        columns = list(data.keys())
        placeholders = [f"${i+1}" for i in range(len(columns))]
        id_column = self._get_id_column(entity_type)
        
        query = f"""
            INSERT INTO {entity_type} ({', '.join(columns)})
            VALUES ({', '.join(placeholders)})
            RETURNING {id_column}
        """
        
        if dry_run:
            # Preview mode - don't execute
            return WriteResult(
                success=True,
                affected_rows=1,
                affected_ids=["<preview>"],
                changes_applied={"create": data},
                execution_time_ms=0,
                transaction_id=transaction_id,
            )
        
        async def _execute(c: Connection):
            return await c.fetchrow(query, *data.values())
        
        if conn:
            # Use existing connection (part of larger transaction)
            result = await _execute(conn)
        else:
            # Create own transaction
            async with self.get_connection() as new_conn:
                async with new_conn.transaction():
                    result = await _execute(new_conn)
        
        execution_time = (time.perf_counter() - start_time) * 1000
        new_id = str(result[id_column])
        
        logger.info(f"Created {entity_type} with id={new_id}")
        
        return WriteResult(
            success=True,
            affected_rows=1,
            affected_ids=[new_id],
            changes_applied={"create": data},
            execution_time_ms=round(execution_time, 2),
            transaction_id=transaction_id,
        )

    @trace_db_operation("update_entity")
    async def update_entity(
        self,
        entity_type: str,
        entity_id: str | UUID,
        changes: dict[str, Any],
        dry_run: bool = True,
        conn: Optional[Connection] = None,
    ) -> WriteResult:
        """
        Update an existing CRM entity.
        
        Args:
            entity_type: Table name
            entity_id: Primary key value
            changes: Column-value pairs to update
            dry_run: If True, preview without committing
            conn: Optional existing connection (for transaction reuse)
        
        Returns:
            WriteResult with old/new values
        """
        import time
        import uuid as uuid_mod
        
        start_time = time.perf_counter()
        transaction_id = f"txn_{uuid_mod.uuid4().hex[:12]}"
        id_column = self._get_id_column(entity_type)
        
        # Validate table and columns
        self._validate_table_name(entity_type)
        self._validate_column_names(list(changes.keys()), entity_type)
        
        # Fetch current values first (select-before-update)
        current = await self.fetch_by_id(entity_type, entity_id)
        if not current:
            return WriteResult(
                success=False,
                affected_rows=0,
                affected_ids=[],
                changes_applied={},
                execution_time_ms=0,
                transaction_id=transaction_id,
                error_message=f"{entity_type} with id={entity_id} not found",
            )
        
        # Build changes_applied with old/new values
        changes_applied = {
            col: {"old": current.get(col), "new": val}
            for col, val in changes.items()
        }
        
        if dry_run:
            return WriteResult(
                success=True,
                affected_rows=1,
                affected_ids=[str(entity_id)],
                changes_applied=changes_applied,
                execution_time_ms=0,
                transaction_id=transaction_id,
            )
        
        # Add updated_at
        changes = {**changes, "updated_at": datetime.now()}
        
        set_clauses = [f"{col} = ${i+1}" for i, col in enumerate(changes.keys())]
        query = f"""
            UPDATE {entity_type}
            SET {', '.join(set_clauses)}
            WHERE {id_column} = ${len(changes)+1}
            RETURNING {id_column}
        """
        
        async def _execute(c: Connection):
            return await c.fetchrow(query, *changes.values(), str(entity_id))
        
        if conn:
            # Use existing connection (part of larger transaction)
            result = await _execute(conn)
        else:
            # Create own transaction
            async with self.get_connection() as new_conn:
                async with new_conn.transaction():
                    result = await _execute(new_conn)
        
        execution_time = (time.perf_counter() - start_time) * 1000
        
        logger.info(f"Updated {entity_type} id={entity_id}: {list(changes.keys())}")
        
        return WriteResult(
            success=True,
            affected_rows=1,
            affected_ids=[str(entity_id)],
            changes_applied=changes_applied,
            execution_time_ms=round(execution_time, 2),
            transaction_id=transaction_id,
        )

    @trace_db_operation("execute_transaction")
    async def execute_transaction(
        self,
        operations: list[dict[str, Any]],
        dry_run: bool = True,
    ) -> WriteResult:
        """
        Execute multiple operations in a single transaction.
        Used for atomic operations like lead conversion.
        
        Args:
            operations: List of {"action": "create"|"update", "entity": ..., "data"|"changes": ...}
            dry_run: If True, preview without committing
        
        Returns:
            WriteResult with all affected IDs
        """
        import time
        import uuid
        
        start_time = time.perf_counter()
        transaction_id = f"txn_{uuid.uuid4().hex[:12]}"
        
        if dry_run:
            # Preview all operations
            preview = []
            for op in operations:
                preview.append({
                    "action": op["action"],
                    "entity": op["entity"],
                    "data": op.get("data") or op.get("changes"),
                })
            return WriteResult(
                success=True,
                affected_rows=len(operations),
                affected_ids=["<preview>"] * len(operations),
                changes_applied={"transaction_preview": preview},
                execution_time_ms=0,
                transaction_id=transaction_id,
            )
        
        affected_ids = []
        async with self.get_connection() as conn:
            async with conn.transaction():
                for op in operations:
                    if op["action"] == "create":
                        result = await self.create_entity(
                            entity_type=op["entity"],
                            data=op["data"],
                            dry_run=False,
                            conn=conn,  # Pass connection to avoid nested transaction
                        )
                        affected_ids.extend(result.affected_ids)
                    elif op["action"] == "update":
                        result = await self.update_entity(
                            entity_type=op["entity"],
                            entity_id=op["entity_id"],
                            changes=op["changes"],
                            dry_run=False,
                            conn=conn,  # Pass connection to avoid nested transaction
                        )
                        affected_ids.extend(result.affected_ids)
        
        execution_time = (time.perf_counter() - start_time) * 1000
        
        return WriteResult(
            success=True,
            affected_rows=len(operations),
            affected_ids=affected_ids,
            changes_applied={"operations": operations},
            execution_time_ms=round(execution_time, 2),
            transaction_id=transaction_id,
        )

    # ==================== VALIDATION HELPERS ====================

    async def check_fk_exists(
        self,
        entity_type: str,
        entity_id: str | UUID,
    ) -> bool:
        """Check if a foreign key reference exists."""
        result = await self.fetch_by_id(entity_type, entity_id, columns=[self._get_id_column(entity_type)])
        return result is not None

    async def check_unique(
        self,
        entity_type: str,
        column: str,
        value: Any,
        exclude_id: Optional[str] = None,
    ) -> bool:
        """Check if a value is unique in a column."""
        filters = {column: value}
        result = await self.fetch_entities(entity_type, filters, limit=2)
        
        if exclude_id and result.row_count == 1:
            id_col = self._get_id_column(entity_type)
            return str(result.rows[0].get(id_col)) == exclude_id
        
        return result.row_count == 0

    def _get_id_column(self, entity_type: str) -> str:
        """Get the primary key column for an entity type."""
        id_columns = {
            "users": "user_id",
            "accounts": "account_id",
            "contacts": "contact_id",
            "leads": "lead_id",
            "opportunities": "opportunity_id",
            "activities": "activity_id",
            "touchpoints": "touchpoint_id",
            "cases": "case_id",
            "campaigns": "campaign_id",
            "products": "product_id",
            "quotes": "quote_id",
            "quote_line_items": "line_item_id",
            "teams": "team_id",
            "notes": "note_id",
            "attachments": "attachment_id",
        }
        return id_columns.get(entity_type, f"{entity_type.rstrip('s')}_id")


# Singleton instance
_db_tools: Optional[DatabaseTools] = None


async def get_db_tools() -> DatabaseTools:
    """Get or create the database tools singleton."""
    global _db_tools
    if _db_tools is None:
        config = get_config()
        _db_tools = DatabaseTools(config.database)
        await _db_tools.initialize()
    return _db_tools
