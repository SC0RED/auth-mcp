"""Tests for MCP server initialization and tool registration."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

from auth_mcp.server import _handlers, _tools, initialize

MOCK_SPEC: dict[str, Any] = {
    "paths": {
        "/auth/login": {
            "post": {
                "operationId": "handle_login_auth_login_post",
                "summary": "Authenticate user",
                "parameters": [],
                "requestBody": {
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "properties": {
                                    "username": {"type": "string"},
                                    "password": {"type": "string"},
                                },
                                "required": ["username", "password"],
                            },
                        },
                    },
                },
            },
        },
        "/internal/v1/organizations": {
            "get": {
                "operationId": ("handle_list_organizations_internal_v1_organizations_get"),
                "summary": "List all organizations",
                "parameters": [
                    {
                        "name": "page",
                        "in": "query",
                        "required": False,
                        "schema": {"type": "integer", "default": 1},
                    },
                ],
            },
        },
        "/internal/v1/organizations/{organization_id}": {
            "get": {
                "operationId": (
                    "handle_get_organization_internal_v1_organizations__organization_id__get"
                ),
                "summary": "Get organization by ID",
                "parameters": [
                    {
                        "name": "organization_id",
                        "in": "path",
                        "required": True,
                        "schema": {"type": "string"},
                    },
                ],
            },
        },
    },
    "components": {"schemas": {}},
}


def _make_mock_client() -> MagicMock:
    client = MagicMock()
    client.request.return_value = {"id": "123"}
    return client


class TestInitialize:
    def test_populates_tools(self):
        initialize(MOCK_SPEC, _make_mock_client())
        assert len(_tools) == 4  # 3 from spec + login_as_user

    def test_populates_handlers(self):
        initialize(MOCK_SPEC, _make_mock_client())
        assert len(_handlers) == 4

    def test_tool_names_match_handlers(self):
        initialize(MOCK_SPEC, _make_mock_client())
        tool_names = {tool.name for tool in _tools}
        handler_names = set(_handlers.keys())
        assert tool_names == handler_names

    def test_clears_previous_state(self):
        initialize(MOCK_SPEC, _make_mock_client())
        assert len(_tools) == 4

        small_spec: dict[str, Any] = {
            "paths": {
                "/auth/login": {
                    "post": {
                        "operationId": "handle_login_auth_login_post",
                        "summary": "Login",
                        "parameters": [],
                    },
                },
            },
            "components": {"schemas": {}},
        }
        initialize(small_spec, _make_mock_client())
        assert len(_tools) == 2  # 1 from spec + login_as_user

    def test_expected_tool_names(self):
        initialize(MOCK_SPEC, _make_mock_client())
        tool_names = {tool.name for tool in _tools}
        assert tool_names == {
            "login",
            "list_organizations",
            "get_organization",
            "login_as_user",
        }


class TestAllOperationsHaveTools:
    def test_all_openapi_operations_have_mcp_tools(self):
        """Every OpenAPI operation must have a corresponding MCP tool (plus login_as_user)."""
        initialize(MOCK_SPEC, _make_mock_client())

        spec_count = sum(
            1
            for methods in MOCK_SPEC["paths"].values()
            for method, operation in methods.items()
            if method in ("get", "post", "put", "patch", "delete") and "operationId" in operation
        )
        assert len(_tools) == spec_count + 1  # +1 for login_as_user
