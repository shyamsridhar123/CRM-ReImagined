# Agent References

Official documentation and implementation resources for the Agentic CRM system agents.

---

## CUGA (Configurable Universal Generalist Agent)

### Overview
CUGA is an open-source, state-of-the-art generalist agent designed for enterprise use cases. It handles complex task execution on web and APIs with structured planning and smart variable management.

**Role in CRM System:** Read-first agent for natural language Q&A, summaries, and exploratory queries.

### Official Resources
- **Repository:** https://github.com/cuga-project/cuga-agent
- **Documentation:** https://docs.cuga.dev
- **Live Demo:** https://huggingface.co/spaces/ibm-research/cuga-agent
- **Discord:** https://discord.gg/aH6rAEEW

### Key Capabilities
- **High-performing generalist agent** — Combines planner-executor and code-act patterns with structured planning
- **Configurable reasoning modes** — Fast, Balanced, and Accurate modes for performance/cost tradeoffs
- **Flexible tool integration** — OpenAPI specs, MCP servers, and Langchain support
- **Human-in-the-loop** — Approval gates and policy-aware instructions
- **Save-and-reuse** — Capture and reuse successful execution paths

### Installation
```bash
# Clone the repository
git clone https://github.com/cuga-project/cuga-agent.git
cd cuga-agent

# Create and activate virtual environment
uv venv --python=3.12 && source .venv/bin/activate

# Install dependencies
uv sync

# Set up environment variables
echo "OPENAI_API_KEY=your-key-here" > .env

# Start the agent
cuga start demo
```

### Configuration for CRM Use Case
```toml
# settings.toml for CRM operations
[demo_mode]
start_url = "http://localhost:7860"

[advanced_features]
mode = 'api'  # API-only mode for CRM queries
api_planner_hitl = true  # Human-in-the-loop for safety

[features]
cuga_mode = "balanced"  # Balance between speed and precision
```

### CRM-Specific Instructions
Create instruction files for CRM domain knowledge:
```
configurations/
└── instructions/
    └── crm/
        ├── answer.md          # Answer formatting for CRM entities
        ├── api_planner.md     # API planning for CRM operations
        ├── code_agent.md      # SQL query generation
        └── reflection.md      # Self-correction rules
```

### Reasoning Modes for CRM

| Mode | Use Case | Latency |
|------|----------|---------|
| `fast` | Simple lookups: "What's the status of account X?" | Low |
| `balanced` | Complex queries: "Top opportunities by stage" | Medium |
| `accurate` | Analysis: "Revenue forecast by territory" | High |

---

## Agent Lightning

### Overview
Agent Lightning is a reinforcement learning-based training framework for AI agents. It allows optimization of agents built with any framework (LangChain, OpenAI SDK, AutoGen, CrewAI, Microsoft Agent Framework) with minimal code changes.

**Role in CRM System:** Write agent for structured mutations with validation, dry-run previews, and confirmation flows. Training/optimization layer for improving agent performance over time.

### Official Resources
- **Repository:** https://github.com/microsoft/agent-lightning
- **Documentation:** https://microsoft.github.io/agent-lightning/
- **arXiv Paper:** https://arxiv.org/abs/2508.03680
- **Discord:** https://discord.gg/RYk7CdvDR7
- **Microsoft Research:** https://www.microsoft.com/en-us/research/project/agent-lightning/

### Key Capabilities
- **Zero code change optimization** — Turn any agent into an optimizable system
- **Framework agnostic** — Works with ANY agent framework
- **Selective optimization** — Target one or more agents in a multi-agent system
- **Multiple algorithms** — Reinforcement Learning, Automatic Prompt Optimization, Supervised Fine-tuning
- **LightningStore** — Central hub for tasks, resources, and traces

### Installation
```bash
# Install from PyPI
pip install agentlightning

# For latest nightly build
pip install --upgrade --index-url https://test.pypi.org/simple/ \
  --extra-index-url https://pypi.org/simple/ --pre agentlightning
```

### Architecture
```
┌─────────────────────────────────────────────────────────────────┐
│                          Your Agent                              │
│  (LangChain / OpenAI SDK / Microsoft Agent Framework / etc.)    │
└─────────────────────────────┬───────────────────────────────────┘
                              │ agl.emit_xxx()
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                       LightningStore                             │
│         (Tasks, Resources, Traces - Central Hub)                 │
└─────────────────────────────┬───────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                         Algorithm                                │
│    (RL / Prompt Optimization / Fine-tuning / Custom)            │
└─────────────────────────────┬───────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                          Trainer                                 │
│     (Streams datasets, ferries resources, updates engine)       │
└─────────────────────────────────────────────────────────────────┘
```

### Integration with CRM Write Operations

```python
import agentlightning as agl
from agentlightning import Trainer, LightningStore

# Initialize store for CRM operations
store = LightningStore(
    name="crm-lightning-store",
    backend="postgresql://localhost:5432/crm_db"
)

# Define CRM write agent with Lightning optimization
class CRMWriteAgent:
    def __init__(self, db_tools):
        self.db_tools = db_tools
        
    async def execute_mutation(self, action: dict) -> dict:
        # Emit action for training/optimization
        agl.emit_action(
            action_type=action["action"],
            entity=action["entity"],
            payload=action["changes"]
        )
        
        # Validation and execution
        result = await self.db_tools.execute_transaction(
            operations=[action],
            dry_run=action.get("dry_run", True)
        )
        
        # Emit reward signal based on success
        agl.emit_reward(
            success=result.success,
            affected_rows=result.affected_rows,
            validation_passed=True
        )
        
        return result
```

### Tracing for CRM Operations
```python
from agentlightning.tracer import Tracer

# Configure tracer for CRM audit trail
tracer = Tracer(
    otlp_endpoint="http://localhost:4317",
    service_name="crm-lightning-agent",
    collect_prompts=True,
    collect_tool_calls=True
)

# All prompts, tool calls, and rewards are automatically traced
```

---

## Two-Agent Pattern Integration

### Routing Logic

```python
from cuga import CUGAAgent
from agentlightning import LightningAgent

class CRMOrchestrator:
    """Routes intents to CUGA (read) or Lightning (write)."""
    
    def __init__(self):
        self.cuga = CUGAAgent(mode="balanced")
        self.lightning = LightningAgent()
        
    async def route(self, user_intent: str, context: dict) -> dict:
        intent_type = self.classify_intent(user_intent)
        
        if intent_type in ["query", "summarize", "analyze", "suggest"]:
            # Read operation → CUGA
            return await self.cuga.handle(user_intent, context)
        
        elif intent_type in ["create", "update", "delete", "convert"]:
            # Write operation → Lightning with confirmation
            preview = await self.lightning.dry_run(user_intent, context)
            
            if not context.get("user_confirmed"):
                return {
                    "status": "awaiting_confirmation",
                    "preview": preview,
                    "message": self.format_confirmation_prompt(preview)
                }
            
            return await self.lightning.execute(user_intent, context)
        
        else:
            # Ambiguous → ask for clarification
            return await self.cuga.disambiguate(user_intent, context)
```

### Handoff Protocol

```
┌────────────────────────────────────────────────────────────────────┐
│                        User Request                                 │
└──────────────────────────────┬─────────────────────────────────────┘
                               │
                               ▼
┌──────────────────────────────────────────────────────────────────────┐
│                        Orchestrator                                   │
│  1. Classify intent (read vs write)                                  │
│  2. Check read-only mode                                             │
│  3. Route to appropriate agent                                       │
└──────────────────────────────┬───────────────────────────────────────┘
                               │
           ┌───────────────────┴───────────────────┐
           │                                       │
           ▼                                       ▼
┌──────────────────────┐             ┌──────────────────────────────────┐
│        CUGA          │             │        Agent Lightning            │
│  (Read Operations)   │             │      (Write Operations)           │
│                      │             │                                   │
│  • NL Q&A           │   handoff   │  • Dry-run preview                │
│  • Summaries        │ ──────────► │  • Validation checks              │
│  • Suggestions      │             │  • User confirmation              │
│  • Context building │             │  • Transactional execution        │
└──────────────────────┘             └──────────────────────────────────┘
```

---

## Deployment Configuration

### Docker Compose Setup
```yaml
version: '3.8'
services:
  postgres:
    image: postgres:15
    environment:
      POSTGRES_DB: crm_db
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: postgres
    ports:
      - "5432:5432"
    volumes:
      - crm_data:/var/lib/postgresql/data

  cuga-agent:
    build: ./cuga-agent
    environment:
      OPENAI_API_KEY: ${OPENAI_API_KEY}
      AGENT_SETTING_CONFIG: settings.openai.toml
      CRM_DB_HOST: postgres
    ports:
      - "7860:7860"
    depends_on:
      - postgres

  lightning-store:
    image: agentlightning/store:latest
    environment:
      DATABASE_URL: postgresql://postgres:postgres@postgres:5432/crm_db
    ports:
      - "8080:8080"
    depends_on:
      - postgres

  otel-collector:
    image: otel/opentelemetry-collector:latest
    ports:
      - "4317:4317"  # gRPC
      - "4318:4318"  # HTTP

volumes:
  crm_data:
```

---

## Tracing and Observability

### OpenTelemetry Setup

The Agentic CRM system uses OpenTelemetry for distributed tracing across CUGA and Lightning agent operations.

#### AI Toolkit Trace Viewer (VS Code)

The easiest way to view traces during development is with AI Toolkit's built-in trace viewer:

1. Open VS Code Command Palette (`Ctrl+Shift+P`)
2. Run: `AI Toolkit: Open Trace Viewer`
3. Traces will be collected from `localhost:4317` (gRPC) or `localhost:4318` (HTTP)

#### Tracing Architecture

```
┌─────────────┐     ┌─────────────┐     ┌──────────────────┐
│   CUGA      │     │  Lightning  │     │   Orchestrator   │
│  (reads)    │     │  (writes)   │     │   (routing)      │
└──────┬──────┘     └──────┬──────┘     └────────┬─────────┘
       │                   │                      │
       └───────────────────┼──────────────────────┘
                           │
                    ┌──────▼──────┐
                    │   OTLP      │
                    │  Exporter   │
                    └──────┬──────┘
                           │
              ┌────────────┴────────────┐
              ▼                         ▼
    ┌──────────────────┐      ┌────────────────────┐
    │ AI Toolkit       │      │ Jaeger/Zipkin/     │
    │ Trace Viewer     │      │ Azure Monitor      │
    └──────────────────┘      └────────────────────┘
```

#### Span Attributes

Custom CRM-specific span attributes for filtering and analysis:

| Attribute | Description | Example Values |
|-----------|-------------|----------------|
| `crm.agent.name` | Agent handling the operation | `cuga`, `lightning` |
| `crm.operation.name` | Operation name | `fetch_accounts`, `update_stage` |
| `crm.entity.type` | CRM entity type | `account`, `contact`, `opportunity` |
| `crm.entity.id` | Entity ID | `acc-123`, `opp-456` |
| `crm.operation.action` | Action type | `read`, `create`, `update`, `delete` |
| `crm.operation.dry_run` | Preview mode | `true`, `false` |
| `crm.query.row_count` | Rows returned | `10`, `100` |
| `crm.validation.passed` | Validation result | `true`, `false` |

#### Code Example

```python
from src.observability import setup_tracing, trace_crm_operation

# Initialize tracing
setup_tracing(
    service_name="agentic-crm",
    otlp_endpoint="http://localhost:4317",
    enable_sensitive_data=False,
)

# Trace a CRM operation
with trace_crm_operation(
    operation_name="fetch_account_opportunities",
    agent="cuga",
    entity_type="opportunity",
    entity_id="opp-123",
    action="read",
) as span:
    result = await db.fetch_entities("opportunities", ...)
    span.set_attribute("crm.result_count", result.row_count)
```

### Environment Variables
```bash
# .env file for Agentic CRM

# Database
CRM_DB_HOST=localhost
CRM_DB_PORT=5432
CRM_DB_NAME=crm_db
CRM_DB_USER=postgres
CRM_DB_PASSWORD=postgres

# AI/Model
OPENAI_API_KEY=sk-...
AZURE_AI_ENDPOINT=https://your-endpoint.openai.azure.com/
AZURE_AI_MODEL_DEPLOYMENT=gpt-4o

# CUGA Configuration
AGENT_SETTING_CONFIG=settings.openai.toml
CUGA_MODE=balanced

# Agent Lightning
LIGHTNING_STORE_URL=http://localhost:8080
LIGHTNING_TRAINING_ENABLED=false

# Tracing
TRACING_ENABLED=true
OTLP_ENDPOINT=http://localhost:4317
SERVICE_NAME=agentic-crm

# Safety
READ_ONLY_MODE=false
MAX_RETRY_ATTEMPTS=3
CIRCUIT_BREAKER_THRESHOLD=5
```

---

## References

### CUGA
- Paper: IBM Research CUGA Project
- Benchmarks: #1 on AppWorld, Top-tier on WebArena
- License: Apache 2.0

### Agent Lightning
- Paper: [Agent Lightning: Train ANY AI Agents with Reinforcement Learning](https://arxiv.org/abs/2508.03680)
- Citation:
  ```bibtex
  @misc{luo2025agentlightningtrainai,
      title={Agent Lightning: Train ANY AI Agents with Reinforcement Learning},
      author={Xufang Luo and Yuge Zhang and Zhiyuan He and Zilong Wang and 
              Siyun Zhao and Dongsheng Li and Luna K. Qiu and Yuqing Yang},
      year={2025},
      eprint={2508.03680},
      archivePrefix={arXiv},
      primaryClass={cs.AI},
      url={https://arxiv.org/abs/2508.03680},
  }
  ```
- License: MIT
