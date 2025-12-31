#!/bin/bash
# Start the Agentic CRM system with real CUGA and Agent Lightning
#
# This script:
# 1. Starts the CRM MCP Server (connects to PostgreSQL)
# 2. Starts CUGA with the CRM MCP configuration
# 3. Opens browser to CUGA UI at http://localhost:7860

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$SCRIPT_DIR"

echo "=========================================="
echo "  Agentic CRM - Starting Services"
echo "=========================================="

# Load environment variables
if [ -f "$PROJECT_DIR/.env" ]; then
    export $(grep -v '^#' "$PROJECT_DIR/.env" | xargs)
fi

# Check if Docker PostgreSQL is running
if ! docker ps | grep -q crm-postgres; then
    echo "⚠️  PostgreSQL container not running. Starting it..."
    docker start crm-postgres 2>/dev/null || echo "Container doesn't exist - make sure DB is available"
fi

# Cleanup function
cleanup() {
    echo ""
    echo "🛑 Shutting down..."
    kill $CRM_MCP_PID 2>/dev/null || true
    exit 0
}
trap cleanup SIGINT SIGTERM

# 1. Start CRM MCP Server
echo ""
echo "📦 Starting CRM MCP Server on port ${CRM_MCP_PORT:-8010}..."
cd "$PROJECT_DIR/mcp_servers"
pip install -q fastmcp asyncpg pydantic 2>/dev/null

python crm_mcp_server.py &
CRM_MCP_PID=$!
echo "   CRM MCP Server PID: $CRM_MCP_PID"

# Wait for MCP server to be ready
sleep 3
if ! kill -0 $CRM_MCP_PID 2>/dev/null; then
    echo "❌ CRM MCP Server failed to start"
    exit 1
fi
echo "✅ CRM MCP Server ready at http://localhost:${CRM_MCP_PORT:-8010}/sse"

# 2. Start CUGA with CRM configuration
echo ""
echo "🦉 Starting CUGA Agent..."
cd "$PROJECT_DIR/cuga-agent"

# Set MCP config to use our CRM server
export MCP_SERVERS_FILE="$PROJECT_DIR/cuga-agent/src/cuga/backend/tools_env/registry/config/mcp_servers_crm_db.yaml"

# Skip browser auto-launch (WSL/headless environment)
export CUGA_TEST_ENV=true

# Activate CUGA venv and start
source .venv/bin/activate
cd src
uvicorn cuga.backend.server.main:app --host 127.0.0.1 --port 7860

# This will block until Ctrl+C
cleanup
