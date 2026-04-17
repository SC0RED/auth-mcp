<p align="center">
  <img src="docs/banner.svg" alt="auth-mcp — OpenAPI to MCP tools, automatically" width="100%"/>
</p>

# auth-mcp

An **OpenAPI-driven MCP server** that exposes the [`auth-engine`](https://github.com/SC0RED/auth-engine) backend as tools for AI assistants (Claude Desktop, Cursor, Claude Code, VS Code).

**What this means in practice:** you can ask Claude things like *"Onboard a new hospital tenant with admin@acme.dev"* or *"Log in as that tenant admin and try to create a facility as a viewer"* — and Claude will call the right API endpoints automatically.

> **New to MCP?** The [Model Context Protocol](https://modelcontextprotocol.io) lets AI assistants call tools running on your local machine. This server bridges any OpenAPI-documented backend to AI assistants with zero manual tool definitions — it reads the spec and generates tools on the fly.

## How It Works

```
AI Tool (Claude/Cursor)  ──►  auth-mcp  ──►  auth-engine API
    (MCP protocol)           (stdio)         (HTTP + JWT)
```

1. On startup, authenticates with auth-engine via `POST /auth/login`
2. Fetches the OpenAPI spec from `GET /openapi.json`
3. Generates one MCP tool per endpoint, with input schemas derived from the spec
4. Exposes the tools over stdio to any MCP-compatible AI tool

Result: **74 MCP tools** covering login, user management, RBAC, onboarding, and audit — without writing any tool definitions by hand.

---

## Quick Start

### Option A: Against a local auth-engine (no AWS, fully offline)

**Step 1 — Start auth-engine** (in a separate terminal):

```bash
# Clone and set up auth-engine (one-time)
git clone https://github.com/SC0RED/auth-engine.git
cd auth-engine
uv sync --dev
make bootstrap        # Starts Docker DB, runs migrations, seeds admin

# Start the server
make dev-local        # API at http://localhost:8100
```

Seeded admin credentials (printed by `make bootstrap`):
- Email: `admin@local.dev`
- Password: `admin123!`

**Step 2 — Set up auth-mcp:**

```bash
# Clone this repo
git clone https://github.com/SC0RED/auth-mcp.git
cd auth-mcp
uv sync --dev

# Create .env pointing at the local backend
cat > .env <<EOF
APP_API_URL=http://localhost:8100
APP_USERNAME=admin@local.dev
APP_PASSWORD=admin123!
EOF

# Smoke test (should start silently on stdio — Ctrl+C to stop)
uv run auth-mcp
```

### Option B: Against a deployed AWS auth-engine

```bash
cd auth-mcp
uv sync --dev
cp .env.example .env
# Edit .env:
#   APP_API_URL=https://<api-id>.execute-api.<region>.amazonaws.com/development
#   APP_USERNAME=<your-admin-email>
#   APP_PASSWORD=<your-admin-password>

uv run auth-mcp
```

---

## Connecting from AI Tools

### Claude Code (CLI)

Create or edit `.mcp.json` in any project directory (this repo includes one at the root):

```json
{
  "mcpServers": {
    "auth": {
      "command": "uv",
      "args": ["--directory", "/absolute/path/to/auth-mcp", "run", "auth-mcp"],
      "env": {
        "APP_API_URL": "http://localhost:8100",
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
      "args": ["--directory", "/absolute/path/to/auth-mcp", "run", "auth-mcp"],
      "env": {
        "APP_API_URL": "http://localhost:8100",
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
      "args": ["--directory", "/absolute/path/to/auth-mcp", "run", "auth-mcp"],
      "env": {
        "APP_API_URL": "http://localhost:8100",
        "APP_USERNAME": "admin@local.dev",
        "APP_PASSWORD": "admin123!"
      }
    }
  }
}
```

---

## Example Workflows

Once connected, use natural language. The AI picks the right tools and parameters.

### Onboard a new tenant

> "Onboard a new tenant called Acme Healthcare. It's a hospital in Chicago, IL 60601. Admin is admin@acme-health.dev (Acme Admin)."

The AI calls `mcp__auth__onboard_tenant`, which creates the organization, a facility, default roles (TENANT_ADMIN, VIEWER), and the admin user.

### List all tenants

> "Show me all tenants."

The AI calls `mcp__auth__list_organizations` and formats the results.

### Drill into a specific tenant

> "List all users in Acme Healthcare."
> "What roles exist, and what permissions do they have?"

The AI calls `mcp__auth__internal_list_users` (filtered by org) and `mcp__auth__internal_list_roles` respectively.

### Test RBAC end-to-end

> "Create a viewer user in Acme Healthcare, then log in as that user and try to create a new facility — should fail."

The AI:
1. Calls `mcp__auth__tenant_create_user_direct` with the viewer role
2. Calls `mcp__auth__login_as_user` to get a viewer token
3. Calls `mcp__auth__tenant_create_facility` with the viewer token as `auth_token`
4. Reports the `403 Insufficient permissions: tenant_facilities:create` error

### Bulk operations

> "Create 3 new facilities in Acme Healthcare: North, South, and West campuses."

The AI calls `mcp__auth__tenant_create_facility` three times in parallel.

---

## How Authentication Works

The MCP server bootstraps as an **internal admin** using credentials from `.env` or the MCP config. From there:

- **Internal admin tools** (`mcp__auth__internal_*`, `mcp__auth__list_organizations`, `mcp__auth__onboard_tenant`, etc.) run with the bootstrap credentials by default.
- **Tenant tools** (`mcp__auth__tenant_*`, `mcp__auth__get_my_organization`, etc.) require an `auth_token` parameter.
- Use `mcp__auth__login_as_user` to get a token for a specific tenant user, then pass it via `auth_token` on subsequent calls.

This mirrors the actual RBAC boundary in auth-engine:
- Internal admins can't access `/api/v1/*` tenant routes (route isolation)
- Tenant users can't access `/internal/v1/*` admin routes
- Passing a tenant token proves the caller's identity to the backend

---

## Tool Categories

All 74 tools, grouped by resource:

| Category | Example tools | Scope |
|----------|---------------|-------|
| **Auth** | `login`, `logout`, `refresh`, `login_as_user` | Public |
| **Password** | `change_password`, `forgot_password`, `reset_password` | Authenticated |
| **MFA** | `setup_mfa`, `verify_mfa` | Authenticated |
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

---

## Environment Variables

| Variable | Description | Required |
|----------|-------------|----------|
| `APP_API_URL` | Backend API base URL (must start with `http://` or `https://`) | Yes |
| `APP_USERNAME` | Admin username or email for bootstrap auth | Yes |
| `APP_PASSWORD` | Admin password | Yes |
| `APP_ENVIRONMENT` | CloudFormation stack env for auto-discovery (Cognito mode only) | No (default: `development`) |
| `APP_USER_POOL_ID` | Cognito pool ID (Cognito mode only, usually auto-discovered) | No |
| `APP_CLIENT_ID` | Cognito app client ID (Cognito mode only) | No |

> **Important:** The `.env` file is loaded at startup with `override=True`, meaning values in `.env` **take precedence over** values passed via MCP config. If you're changing endpoints, update `.env` too — or delete it and rely entirely on the MCP config.

---

## Troubleshooting

### "Failed to reconnect to auth" in Claude Code

1. Check `.env` doesn't have placeholder values (`PENDING_DEPLOY`, etc.)
2. Verify `APP_API_URL` starts with `http://` or `https://`
3. Confirm the backend is running: `curl $APP_API_URL/`
4. Test credentials directly: `curl -X POST $APP_API_URL/auth/login -H "Content-Type: application/json" -d '{"username":"...","password":"..."}'`
5. Run standalone to see stderr: `uv run auth-mcp`

### "Request URL is missing an 'http://' or 'https://' protocol"

Your `.env` has a non-URL `APP_API_URL`. Common cause: a placeholder from an earlier setup step.

### Empty `access_token` from `login_as_user` (Cognito mode only)

The user has a pending Cognito challenge (force password change or MFA enrollment). Set a permanent password via the AWS CLI:

```bash
aws cognito-idp admin-set-user-password \
  --user-pool-id <pool-id> \
  --username <email> \
  --password <new-password> \
  --permanent \
  --region <region>
```

> This issue doesn't apply to local mode — `LocalAuthProvider` handles password hashing directly without challenges.

### Tool calls return `401 Unauthorized`

The bootstrap credentials aren't valid, or the user exists in Cognito but not in the database (Cognito mode). Log in via curl first to isolate the issue.

---

## Testing

```bash
uv sync --dev
uv run python -m pytest tests/ -q
# → 45 tests pass
```

---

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

---

## License

MIT — see [LICENSE](LICENSE).
