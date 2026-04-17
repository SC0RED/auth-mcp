# auth-mcp

An OpenAPI-driven MCP server that connects AI tools (Claude Desktop, Cursor, VS Code) to the `auth-engine` backend. Auto-generates MCP tools from the backend's OpenAPI spec — no manual tool definitions needed.

## How It Works

```
AI Tool (Claude, Cursor)  →  auth-mcp  →  auth-engine API
     (MCP protocol)          (stdio)       (HTTP + JWT)
```

1. On startup, authenticates with the backend via `/auth/login`
2. Fetches the OpenAPI spec from `/openapi.json`
3. Generates MCP tools for every endpoint in the spec
4. Exposes them over stdio for any MCP-compatible AI tool

## Quick Start

### 1. Start the auth-engine backend locally

```bash
cd /path/to/auth-engine

# Start PostgreSQL
docker compose up -d

# Run the API server
make dev
# → http://localhost:8000
```

### 2. Configure the MCP server

```bash
cd /path/to/auth-mcp

# Copy and edit the env file
cp .env.example .env
# Set APP_USERNAME and APP_PASSWORD to valid admin credentials
```

### 3. Run the MCP server

```bash
uv run auth-mcp
```

### 4. Connect from Claude Desktop / Cursor

Add to your MCP config (e.g., `~/.claude/claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "auth": {
      "command": "uv",
      "args": ["--directory", "/path/to/auth-mcp", "run", "auth-mcp"],
      "env": {
        "APP_API_URL": "http://localhost:8000",
        "APP_USERNAME": "admin@example.com",
        "APP_PASSWORD": "your-password"
      }
    }
  }
}
```

## Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `APP_API_URL` | Backend API base URL | — (required) |
| `APP_USERNAME` | Admin username for MCP authentication | — (required) |
| `APP_PASSWORD` | Admin password for MCP authentication | — (required) |
| `APP_ENVIRONMENT` | For CloudFormation auto-discovery | `development` |
| `APP_USER_POOL_ID` | Cognito pool ID (optional, for direct Cognito auth) | — |
| `APP_CLIENT_ID` | Cognito client ID (optional) | — |

## Testing

```bash
uv sync --dev
uv run python -m pytest tests/ -q
```
