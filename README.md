# auth-mcp

An OpenAPI-driven MCP server that connects AI tools (Claude Desktop, Cursor, Claude Code, VS Code) to the [`auth-engine`](../auth-engine) backend. Auto-generates MCP tools from the backend's OpenAPI spec — **74 tools** with zero manual definitions.

## How It Works

```
AI Tool (Claude/Cursor)  ──►  auth-mcp  ──►  auth-engine API
    (MCP protocol)           (stdio)         (HTTP + JWT)
```

1. On startup, authenticates with the backend via `POST /auth/login`
2. Fetches the OpenAPI spec from `GET /openapi.json`
3. Generates one MCP tool per endpoint, with input schemas derived from the spec
4. Exposes them over stdio for any MCP-compatible AI tool

## Quick Start

### Option A: Against a local backend

```bash
# 1. Start auth-engine backend (separate terminal)
cd /path/to/auth-engine
docker compose up -d
make migrate
AUTH_PROVIDER=local make dev
# → http://localhost:8000

# 2. Seed an admin user (one-time)
cd /path/to/auth-engine
DATABASE_URL="postgresql+asyncpg://srilakshmi@localhost:5432/app" \
  uv run python scripts/seed_local.py

# 3. Configure the MCP server
cd /path/to/auth-mcp
cp .env.example .env
# Edit .env with the seed output:
#   APP_API_URL=http://localhost:8000
#   APP_USERNAME=admin@local.dev
#   APP_PASSWORD=admin123!

# 4. Run standalone to verify
uv sync --dev
uv run auth-mcp
# Should start cleanly on stdio — Ctrl+C to stop
```

### Option B: Against a deployed AWS backend

```bash
cd /path/to/auth-mcp
cp .env.example .env
# Edit .env with your deployed endpoint:
#   APP_API_URL=https://<api-id>.execute-api.<region>.amazonaws.com/development
#   APP_USERNAME=<your-admin-email>
#   APP_PASSWORD=<your-admin-password>

uv run auth-mcp
```

## Connecting from AI Tools

### Claude Code (CLI)

Add to `.mcp.json` in any project directory (this repo includes one at root):

```json
{
  "mcpServers": {
    "auth": {
      "command": "uv",
      "args": ["--directory", "/path/to/auth-mcp", "run", "auth-mcp"],
      "env": {
        "APP_API_URL": "http://localhost:8000",
        "APP_USERNAME": "admin@local.dev",
        "APP_PASSWORD": "admin123!"
      }
    }
  }
}
```

Then run `/mcp` in Claude Code to load the connection. Tools appear as `mcp__auth__login_as_user`, `mcp__auth__list_organizations`, etc.

### Claude Desktop

Add to `~/.claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "auth": {
      "command": "uv",
      "args": ["--directory", "/path/to/auth-mcp", "run", "auth-mcp"],
      "env": {
        "APP_API_URL": "http://localhost:8000",
        "APP_USERNAME": "admin@local.dev",
        "APP_PASSWORD": "admin123!"
      }
    }
  }
}
```

Restart Claude Desktop.

### Cursor

Add to `.cursor/mcp.json` in your project:

```json
{
  "mcpServers": {
    "auth": {
      "command": "uv",
      "args": ["--directory", "/path/to/auth-mcp", "run", "auth-mcp"],
      "env": {
        "APP_API_URL": "http://localhost:8000",
        "APP_USERNAME": "admin@local.dev",
        "APP_PASSWORD": "admin123!"
      }
    }
  }
}
```

## Example Workflows

Once connected, you can use natural language. Claude will invoke the right tools automatically.

### Onboard a new tenant

> "Onboard a new tenant called Acme Healthcare. It's a hospital in Chicago, IL 60601.  Admin is admin@acme-health.dev (Acme Admin)."

Claude calls `mcp__auth__onboard_tenant` which creates the org, facility, default roles (TENANT_ADMIN, VIEWER), and the admin user.

### List all tenants

> "Show me all tenants."

Claude calls `mcp__auth__list_organizations`.

### List users in a specific tenant

> "List all users in Acme Healthcare."

Claude calls `mcp__auth__internal_list_users` with the org_id filter.

### Test RBAC — log in as a viewer and try to create a facility

> "Log in as viewer@acme-health.dev (password: AcmeViewer123!) and try to create a new facility."

Claude:
1. Calls `mcp__auth__login_as_user` to get a viewer token
2. Passes that token as `auth_token` to `mcp__auth__tenant_create_facility`
3. Reports the 403 "Insufficient permissions: tenant_facilities:create" error

### Inspect roles and permissions

> "What roles exist in the database, and what are their permissions?"

Claude calls `mcp__auth__internal_list_roles` and formats the permissions per screen (view/create/edit/delete).

## How Authentication Works

The MCP server bootstraps as an internal admin using credentials from `.env` or the MCP config. From there:

- **Internal admin tools** (`mcp__auth__internal_*`, `mcp__auth__list_organizations`, etc.) run with the bootstrap credentials by default
- **Tenant tools** (`mcp__auth__tenant_*`, `mcp__auth__get_my_organization`, etc.) require an `auth_token` parameter
- Use `mcp__auth__login_as_user` to get a token for a specific user, then pass it via `auth_token` on subsequent calls

This mirrors the actual RBAC boundary:
- Internal admins can't access tenant routes (route isolation)
- Tenant users can't access internal routes
- Passing a tenant token proves the caller's identity to the backend

## Tool Categories

All 74 tools are grouped by resource:

| Category | Example tools | Scope |
|----------|---------------|-------|
| **Auth** | `login`, `logout`, `refresh`, `login_as_user` | Public |
| **Password** | `change_password`, `forgot_password`, `reset_password` | Auth'd |
| **MFA** | `setup_mfa`, `verify_mfa` | Auth'd |
| **SSO** | `sso_authorize`, `sso_callback` | Public |
| **Invitation** | `accept_invitation` | Public |
| **Tenant org** | `get_my_organization`, `update_my_organization`, `get_management_config` | Tenant |
| **Tenant users** | `tenant_list_users`, `tenant_create_user_direct`, `tenant_assign_role` | Tenant |
| **Tenant roles** | `tenant_list_roles`, `tenant_create_role`, `tenant_update_role` | Tenant |
| **Tenant facilities** | `tenant_list_facilities`, `tenant_create_facility` | Tenant |
| **Tenant screens** | `tenant_list_screens`, `tenant_get_screen` | Tenant |
| **Profile** | `get_current_user_profile`, `update_current_user_profile` | Tenant |
| **Internal orgs** | `list_organizations`, `create_organization`, `onboard_tenant` | Internal |
| **Internal users** | `internal_list_users`, `internal_create_user_direct` | Internal |
| **Internal roles** | `internal_list_roles`, `internal_create_role` | Internal |
| **Internal facilities** | `internal_list_facilities`, `internal_create_facility` | Internal |
| **Tenant data** | `get_tenant_organization`, `list_tenant_users`, `list_tenant_audit_logs` | Internal (any tenant) |

## Environment Variables

| Variable | Description | Required |
|----------|-------------|----------|
| `APP_API_URL` | Backend API base URL (no trailing slash) | Yes |
| `APP_USERNAME` | Admin username or email for bootstrap auth | Yes |
| `APP_PASSWORD` | Admin password | Yes |
| `APP_ENVIRONMENT` | CloudFormation stack env for auto-discovery | No (default: `development`) |
| `APP_USER_POOL_ID` | Cognito pool ID for direct Cognito flows | No |
| `APP_CLIENT_ID` | Cognito app client ID | No |

The `.env` file is loaded at startup with `override=True`, so values in `.env` **override** those passed via MCP config. Keep `.env` authoritative or delete it if you only use MCP config.

## Troubleshooting

### "Failed to reconnect to auth" in Claude Code

Check:
1. `.env` in auth-mcp doesn't have placeholder values (e.g., `PENDING_DEPLOY`)
2. `APP_API_URL` starts with `http://` or `https://`
3. Backend is actually running and reachable
4. Credentials are valid (try them against `/auth/login` directly with curl)

Verify by running standalone:
```bash
cd /path/to/auth-mcp
uv run auth-mcp
# Should start silently on stdio. Errors are printed on stderr.
```

### "Request URL is missing an 'http://' or 'https://' protocol"

The `.env` file has a non-URL value like `PENDING_DEPLOY`. Fix `APP_API_URL` in `.env`.

### Empty `access_token` from `login_as_user`

The user has a Cognito challenge pending (force password change or MFA). Set a permanent password:

```bash
aws cognito-idp admin-set-user-password \
  --user-pool-id <pool-id> \
  --username <email> \
  --password <new-password> \
  --permanent \
  --region <region>
```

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

tests/                 Unit tests (45 tests)
.mcp.json              Ready-to-use MCP config for Claude Code
.env.example           Template for local credentials
```
