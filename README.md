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

## Local Development

### Prerequisites

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) (Python package manager)
- A running `auth-engine` instance (local or remote)

### 1. Start the auth-engine backend

```bash
cd /path/to/auth-engine

# Start PostgreSQL
docker compose up -d

# Run migrations
make migrate

# Start the dev server
make dev
# → http://localhost:8000
```

See the [auth-engine README](../auth-engine/README.md) for full setup including tenant onboarding and creating an admin user.

### 2. Install MCP server dependencies

```bash
cd /path/to/auth-mcp
uv sync --dev
```

### 3. Configure environment

Copy the example env file and set your credentials:

```bash
cp .env.example .env
```

Edit `.env`:
```bash
APP_API_URL=http://localhost:8000
APP_USERNAME=admin@example.com
APP_PASSWORD=your-admin-password
```

These credentials are for the admin user created during tenant onboarding.

### 4. Run the MCP server standalone (for testing)

```bash
uv run auth-mcp
```

The server starts on stdio. You should see it authenticate and load tools from the OpenAPI spec. Press Ctrl+C to stop.

### 5. Connect from Claude Desktop

Add to `~/.claude/claude_desktop_config.json`:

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

Restart Claude Desktop. You should see the auth tools available in the tool picker.

### 6. Connect from Cursor

Add to `.cursor/mcp.json` in your project:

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

### 7. Connect from Claude Code (CLI)

Add to `.mcp.json` in the project root (already included in this repo):

```json
{
  "mcpServers": {
    "auth": {
      "command": "uv",
      "args": ["--directory", ".", "run", "auth-mcp"],
      "env": {
        "APP_API_URL": "http://localhost:8000",
        "APP_USERNAME": "admin@example.com",
        "APP_PASSWORD": "your-password"
      }
    }
  }
}
```

## What Tools Are Generated

The MCP server reads the backend's OpenAPI spec and creates one tool per endpoint. For example:

| MCP Tool | Maps To | Description |
|----------|---------|-------------|
| `login_as_user` | `POST /auth/login` | Authenticate as a specific user |
| `list_users` | `GET /api/v1/users` | List organization users |
| `create_user` | `POST /api/v1/users` | Create a new user |
| `invite_user` | `POST /api/v1/users/invite` | Send user invitation |
| `list_roles` | `GET /api/v1/roles` | List organization roles |
| `list_facilities` | `GET /api/v1/facilities` | List facilities |
| `onboard_tenant` | `POST /internal/v1/onboard` | Onboard a new tenant |
| ... | ... | All endpoints from the spec |

Tool names, descriptions, and input schemas are derived automatically from the OpenAPI spec.

## Using Auth Tokens

The MCP server authenticates as an admin user. To test tenant endpoints as a different user:

1. Use the `login_as_user` tool to get an access token for a specific user
2. Pass that token as `auth_token` on subsequent tenant endpoint calls

This lets you test RBAC and tenant isolation through the MCP interface.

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

## Project Structure

```
src/
├── server.py          MCP server — tool registration, stdio transport
├── api_client.py      Authenticated HTTP client (login, refresh, request)
├── openapi_tools.py   OpenAPI spec → MCP tool generator
└── discovery.py       CloudFormation auto-discovery for API URL + Cognito

tests/                 Unit tests
```
