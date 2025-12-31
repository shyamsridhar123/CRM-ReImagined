"""
Configuration management for the Agentic CRM system.
Loads environment variables and provides typed configuration.
"""

import os
from dataclasses import dataclass
from typing import Optional

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class DatabaseConfig:
    """PostgreSQL database configuration."""
    host: str
    port: int
    database: str
    user: str
    password: str
    pool_min_size: int = 5
    pool_max_size: int = 20

    @property
    def connection_string(self) -> str:
        return f"postgresql://{self.user}:{self.password}@{self.host}:{self.port}/{self.database}"


@dataclass(frozen=True)
class AIConfig:
    """AI/Model configuration for Microsoft Foundry."""
    endpoint: str
    model_deployment: str
    api_version: str = "2024-12-01-preview"


@dataclass(frozen=True)
class TracingConfig:
    """OpenTelemetry tracing configuration."""
    enabled: bool
    otlp_endpoint: str
    service_name: str
    enable_sensitive_data: bool


@dataclass(frozen=True)
class CUGAConfig:
    """CUGA agent configuration."""
    endpoint: str
    mode: str  # fast, balanced, accurate
    timeout_seconds: int
    enabled: bool


@dataclass(frozen=True)
class LightningConfig:
    """Agent Lightning configuration."""
    store_url: str
    training_enabled: bool
    llm_provider: str


@dataclass(frozen=True)
class AppConfig:
    """Application-wide configuration."""
    database: DatabaseConfig
    ai: AIConfig
    tracing: TracingConfig
    cuga: CUGAConfig
    lightning: LightningConfig
    read_only_mode: bool
    max_retry_attempts: int
    circuit_breaker_threshold: int
    
    # Convenience properties for backward compatibility
    @property
    def cuga_endpoint(self) -> str:
        return self.cuga.endpoint
    
    @property
    def lightning_store_url(self) -> str:
        return self.lightning.store_url
    
    @property
    def lightning_training_enabled(self) -> bool:
        return self.lightning.training_enabled


def load_config() -> AppConfig:
    """Load configuration from environment variables."""
    return AppConfig(
        database=DatabaseConfig(
            host=os.getenv("CRM_DB_HOST", "localhost"),
            port=int(os.getenv("CRM_DB_PORT", "5432")),
            database=os.getenv("CRM_DB_NAME", "crm_db"),
            user=os.getenv("CRM_DB_USER", "postgres"),
            password=os.getenv("CRM_DB_PASSWORD", "postgres"),
            pool_min_size=int(os.getenv("CRM_DB_POOL_MIN", "5")),
            pool_max_size=int(os.getenv("CRM_DB_POOL_MAX", "20")),
        ),
        ai=AIConfig(
            endpoint=os.getenv("AZURE_OPENAI_ENDPOINT", os.getenv("AZURE_AI_ENDPOINT", "")),
            model_deployment=os.getenv("AZURE_OPENAI_DEPLOYMENT_NAME", os.getenv("AZURE_AI_MODEL_DEPLOYMENT", "gpt-4o")),
            api_version=os.getenv("AZURE_OPENAI_API_VERSION", os.getenv("AZURE_AI_API_VERSION", "2024-12-01-preview")),
        ),
        tracing=TracingConfig(
            enabled=os.getenv("TRACING_ENABLED", "true").lower() == "true",
            otlp_endpoint=os.getenv("OTLP_ENDPOINT", "http://localhost:4317"),
            service_name=os.getenv("SERVICE_NAME", "agentic-crm"),
            enable_sensitive_data=os.getenv("TRACING_SENSITIVE_DATA", "false").lower() == "true",
        ),
        cuga=CUGAConfig(
            endpoint=os.getenv("CUGA_ENDPOINT", "http://localhost:7860"),
            mode=os.getenv("CUGA_MODE", "balanced"),
            timeout_seconds=int(os.getenv("CUGA_TIMEOUT_SECONDS", "60")),
            enabled=os.getenv("CUGA_ENABLED", "true").lower() == "true",
        ),
        lightning=LightningConfig(
            store_url=os.getenv("LIGHTNING_STORE_URL", "http://localhost:8080"),
            training_enabled=os.getenv("LIGHTNING_TRAINING_ENABLED", "false").lower() == "true",
            llm_provider=os.getenv("LIGHTNING_LLM_PROVIDER", "azure"),
        ),
        read_only_mode=os.getenv("READ_ONLY_MODE", "false").lower() == "true",
        max_retry_attempts=int(os.getenv("MAX_RETRY_ATTEMPTS", "3")),
        circuit_breaker_threshold=int(os.getenv("CIRCUIT_BREAKER_THRESHOLD", "5")),
    )


# Singleton config instance
config: Optional[AppConfig] = None


def get_config() -> AppConfig:
    """Get or create the application configuration."""
    global config
    if config is None:
        config = load_config()
    return config
