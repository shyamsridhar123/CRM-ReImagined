# Agentic CRM - Service Startup Guide

This guide documents how to start all services for the Agentic CRM system with CUGA and Agent Lightning.

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                        CUGA UI (7860)                           │
│                   http://localhost:7860                         │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                   Registry Server (8001)                        │
│              Tool discovery & routing for CUGA                  │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                   CRM MCP Server (8010)                         │
│         10 CRM tools exposed via MCP SSE protocol               │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                   PostgreSQL (5432)                             │
│                   Database: crm_db                              │
└─────────────────────────────────────────────────────────────────┘
```

## Prerequisites

1. **PostgreSQL** running on `localhost:5432` with database `crm_db`
2. **Python 3.12+** with virtual environment
3. **Azure OpenAI** credentials configured via environment variables or `.env` file

## Environment Setup

Set the following environment variables or create a `.env` file:

```bash
# Project paths
export CRM_PROJECT_ROOT="$(pwd)"
export CUGA_AGENT_PATH="${CRM_PROJECT_ROOT}/cuga-agent"

# Azure OpenAI
export AZURE_OPENAI_API_KEY="your-api-key"
export AZURE_OPENAI_ENDPOINT="https://your-endpoint.openai.azure.com"
export AZURE_OPENAI_DEPLOYMENT_NAME="gpt-4o"

# Database
export CRM_DB_HOST="localhost"
export CRM_DB_PORT="5432"
export CRM_DB_NAME="crm_db"
export CRM_DB_USER="postgres"
export CRM_DB_PASSWORD="postgres"

# MCP Server
export CRM_MCP_PORT="8010"

# CUGA Settings
export CUGA_TEST_ENV="true"  # Skip browser auto-launch
export MCP_SERVERS_FILE="${CUGA_AGENT_PATH}/src/cuga/backend/tools_env/registry/config/mcp_servers_crm_db.yaml"
```

---

## Service 1: PostgreSQL Database

**Purpose:** Stores all CRM data (accounts, contacts, leads, opportunities, etc.)

```bash
# If using Docker:
docker start postgres-db

# Verify it's running:
docker ps | grep postgres
# OR (if pg_isready is installed)
pg_isready -h localhost -p 5432
# OR (via Docker)
docker exec postgres-db pg_isready -h localhost -p 5432
```

**Port:** 5432  
**Connection:** `postgresql://postgres:postgres@localhost:5432/crm_db`

---

## Service 2: CRM MCP Server

**Purpose:** Exposes CRM database operations as MCP tools that CUGA can call.

**Tools provided:**
| Tool | Description |
|------|-------------|
| `list_accounts` | List CRM accounts with filtering |
| `get_account` | Get detailed account info |
| `list_contacts` | List contacts with filtering |
| `list_opportunities` | List opportunities with filtering |
| `list_leads` | List leads with filtering |
| `search_crm` | Full-text search across entities |
| `get_pipeline_summary` | Get sales pipeline metrics |
| `create_contact` | Create a new contact |
| `update_opportunity_stage` | Update opportunity stage |
| `convert_lead` | Convert lead to account/contact/opportunity |

### Start Command

```bash
cd "${CRM_PROJECT_ROOT}"
source "${CUGA_AGENT_PATH}/.venv/bin/activate"
python mcp_servers/crm_mcp_server.py &
```

**Port:** 8010  
**Endpoint:** `http://localhost:8010/sse`

### Verify

```bash
curl -s http://localhost:8010/sse
# Should return SSE connection or tool list
```

---

## Service 3: CUGA Registry Server

**Purpose:** Discovers and manages available tool servers (MCP servers). CUGA queries this to know what tools are available.

### Start Command

```bash
cd "${CUGA_AGENT_PATH}"
source .venv/bin/activate

# Start registry (MCP_SERVERS_FILE should already be set)
cd src
uvicorn cuga.backend.tools_env.registry.registry.api_registry_server:app --host 127.0.0.1 --port 8001 &
```

**Port:** 8001  
**Endpoint:** `http://localhost:8001`

### Verify

```bash
# Check registry is running
curl -s http://localhost:8001/
# Expected: {"message":"Welcome to the API Registry..."}

# Check CRM tools are registered
curl -s http://localhost:8001/applications
# Expected: [{"name":"crm_database",...}]

# List all available tools
curl -s http://localhost:8001/apis | python3 -m json.tool
```

---

## Service 4: CUGA Demo UI Server

**Purpose:** The main CUGA agent interface - a web UI where users can chat with the AI agent.

### Start Command

```bash
cd "${CUGA_AGENT_PATH}"
source .venv/bin/activate

# Start CUGA UI (CUGA_TEST_ENV and MCP_SERVERS_FILE should already be set)
cd src
uvicorn cuga.backend.server.main:app --host 127.0.0.1 --port 7860
```

**Port:** 7860  
**URL:** `http://localhost:7860`

### Verify

```bash
curl -s -o /dev/null -w "%{http_code}" http://localhost:7860/
# Expected: 200
```

---

## Quick Start (All Services)

Use the provided startup script:

```bash
cd "${CRM_PROJECT_ROOT}"
./start_crm.sh
```

Or run all services manually in separate terminals (ensure environment variables are set first):

### Terminal 1: CRM MCP Server
```bash
cd "${CRM_PROJECT_ROOT}"
source "${CUGA_AGENT_PATH}/.venv/bin/activate"
python mcp_servers/crm_mcp_server.py
```

### Terminal 2: Registry Server
```bash
cd "${CUGA_AGENT_PATH}"
source .venv/bin/activate
cd src
uvicorn cuga.backend.tools_env.registry.registry.api_registry_server:app --host 127.0.0.1 --port 8001
```

### Terminal 3: CUGA Demo UI
```bash
cd "${CUGA_AGENT_PATH}"
source .venv/bin/activate
cd src
uvicorn cuga.backend.server.main:app --host 127.0.0.1 --port 7860
```

> **Note:** The registry server must be started separately before the demo UI.

---

## Environment Variables

| Variable | Purpose | Default |
|----------|---------|---------|
| `CUGA_TEST_ENV` | Skip browser auto-launch | `false` |
| `MCP_SERVERS_FILE` | Path to MCP server config YAML | Built-in default |
| `AZURE_OPENAI_API_KEY` | Azure OpenAI API key | Required |
| `AZURE_OPENAI_ENDPOINT` | Azure OpenAI endpoint URL | Required |
| `CRM_MCP_PORT` | Port for CRM MCP server | `8010` |
| `DB_HOST` | PostgreSQL host | `localhost` |
| `DB_PORT` | PostgreSQL port | `5432` |
| `DB_NAME` | Database name | `crm_db` |
| `DB_USER` | Database user | `postgres` |
| `DB_PASSWORD` | Database password | `postgres` |

---

## Port Summary

| Service | Port | Health Check |
|---------|------|--------------|
| PostgreSQL | 5432 | `pg_isready -h localhost -p 5432` |
| CRM MCP Server | 8010 | `curl http://localhost:8010/sse` |
| Registry | 8001 | `curl http://localhost:8001/` |
| CUGA UI | 7860 | `curl http://localhost:7860/` |

---

## Stopping All Services

### Quick Kill (All at Once)

```bash
# Kill all services by port (recommended)
for port in 7860 8001 8010; do lsof -ti:$port | xargs kill -9 2>/dev/null; done
echo "All services stopped"
```

### Kill by Port (Individual)

```bash
# Kill specific service by port
lsof -ti:7860 | xargs kill -9  # CUGA UI
lsof -ti:8001 | xargs kill -9  # Registry
lsof -ti:8010 | xargs kill -9  # CRM MCP Server
```

### Verify Services Are Stopped

```bash
ss -tlnp | grep -E "7860|8001|8010"
# Should return nothing if all services are stopped
```

---

## Troubleshooting

### Browser crashes in WSL
Set `CUGA_TEST_ENV=true` before starting the demo server.

### CRM tools not appearing in CUGA
1. Verify CRM MCP server is running: `curl http://localhost:8010/sse`
2. Check registry has it: `curl http://localhost:8001/applications`
3. Ensure `MCP_SERVERS_FILE` points to `mcp_servers_crm_db.yaml`

### Database connection errors
1. Check PostgreSQL is running: `pg_isready -h localhost -p 5432`
2. Verify credentials in `mcp_servers/crm_mcp_server.py`

### Port already in use
```bash
# Find and kill process on a port (e.g., 7860)
lsof -ti:7860 | xargs kill -9
```

---

## Using the CRM Agent

Once all services are running, open http://localhost:7860 and try:

- "Show me all accounts"
- "List opportunities in the pipeline"
- "Get the top 5 leads by status"
- "Search for contacts at Acme Corp"
- "What's the pipeline summary?"
- "Create a contact named John Smith for account ID 1"
