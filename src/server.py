"""MCP Server — dynamically generates tools from the OpenAPI specification."""

from __future__ import annotations

import asyncio
import json
from typing import TYPE_CHECKING, Any

import httpx
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

from .api_client import ApiClient
from .openapi_tools import register_tools_from_spec

if TYPE_CHECKING:
    from collections.abc import Callable

_app = Server("app")
_tools: list[Tool] = []
_handlers: dict[str, Callable[[dict[str, Any]], Any]] = {}


@_app.list_tools()
async def handle_list_tools() -> list[Tool]:
    """Return all registered MCP tools."""
    return _tools


@_app.call_tool()
async def handle_call_tool(
    name: str,
    arguments: dict[str, Any] | None,
) -> list[TextContent]:
    """Execute a tool by calling the corresponding API endpoint."""
    handler = _handlers.get(name)
    if handler is None:
        return [TextContent(type="text", text=f"Unknown tool: {name}")]
    try:
        result = await asyncio.to_thread(handler, arguments or {})
    except httpx.HTTPStatusError as error:
        status = error.response.status_code
        try:
            body = error.response.json()
            message = body.get("message", error.response.text)
        except ValueError:
            message = error.response.text
        return [TextContent(type="text", text=f"API error {status}: {message}")]
    return [TextContent(type="text", text=json.dumps(result, default=str))]


def _register_login_tool(client: ApiClient) -> None:
    """Register a login_as_user tool that returns access tokens."""
    _tools.append(
        Tool(
            name="login_as_user",
            description="Authenticate as a specific user via /auth/login and get an access token. "
            "Use the returned access_token as auth_token on tenant endpoints.",
            inputSchema={
                "type": "object",
                "properties": {
                    "username": {
                        "type": "string",
                        "description": "Username or email address.",
                    },
                    "password": {
                        "type": "string",
                        "description": "User password.",
                    },
                },
                "required": ["username", "password"],
            },
        ),
    )

    def handler(arguments: dict[str, Any]) -> Any:
        return client.login_user(
            username=arguments["username"],
            password=arguments["password"],
        )

    _handlers["login_as_user"] = handler


def initialize(spec: dict[str, Any], client: ApiClient) -> None:
    """Populate MCP tools from an OpenAPI specification."""
    _tools.clear()
    _handlers.clear()
    register_tools_from_spec(_tools, _handlers, spec, client)
    _register_login_tool(client)


async def _run_server() -> None:
    """Run the MCP server over stdio."""
    async with stdio_server() as (read_stream, write_stream):
        await _app.run(
            read_stream,
            write_stream,
            _app.create_initialization_options(),
        )


def main() -> None:
    """Entry point: authenticate, register tools, then run server."""
    from pathlib import Path  # noqa: PLC0415

    from dotenv import load_dotenv  # noqa: PLC0415

    load_dotenv(Path(__file__).resolve().parent.parent / ".env", override=True)

    client = ApiClient()
    client.authenticate()
    spec = client.fetch_openapi_spec()
    initialize(spec, client)
    asyncio.run(_run_server())
