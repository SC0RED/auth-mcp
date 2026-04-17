"""Tests for OpenAPI-to-MCP tool generation."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

from auth_mcp.openapi_tools import (
    _extract_base_name,
    build_input_schema,
    build_tool_name,
    create_tool_handler,
    register_tools_from_spec,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

MOCK_SPEC: dict[str, Any] = {
    "openapi": "3.1.0",
    "info": {"title": "Test API", "version": "0.1.0"},
    "paths": {
        "/internal/v1/organizations": {
            "get": {
                "operationId": "handle_list_organizations_internal_v1_organizations_get",
                "summary": "List all organizations",
                "parameters": [
                    {
                        "name": "status",
                        "in": "query",
                        "required": False,
                        "schema": {"type": "string"},
                    },
                    {
                        "name": "page",
                        "in": "query",
                        "required": False,
                        "schema": {"type": "integer", "default": 1},
                    },
                ],
            },
            "post": {
                "operationId": "handle_create_organization_internal_v1_organizations_post",
                "summary": "Create an organization",
                "parameters": [],
                "requestBody": {
                    "content": {
                        "application/json": {
                            "schema": {
                                "$ref": "#/components/schemas/OrganizationCreate",
                            },
                        },
                    },
                },
            },
        },
        "/internal/v1/organizations/{organization_id}": {
            "get": {
                "operationId": (
                    "handle_get_organization_internal_v1_organizations__organization_id__get"
                ),
                "summary": "Get an organization by ID",
                "parameters": [
                    {
                        "name": "organization_id",
                        "in": "path",
                        "required": True,
                        "schema": {"type": "string", "format": "uuid"},
                    },
                ],
            },
        },
        "/api/v1/facilities": {
            "get": {
                "operationId": "handle_list_facilities_api_v1_facilities_get",
                "summary": "List tenant facilities",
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
        "/internal/v1/facilities": {
            "get": {
                "operationId": "handle_list_facilities_internal_v1_facilities_get",
                "summary": "List all facilities",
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
    },
    "components": {
        "schemas": {
            "OrganizationCreate": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "type_id": {"type": "string", "format": "uuid"},
                },
                "required": ["name", "type_id"],
            },
        },
    },
}


def _make_mock_client() -> MagicMock:
    client = MagicMock()
    client.request.return_value = {"id": "123"}
    return client


# ---------------------------------------------------------------------------
# _extract_base_name
# ---------------------------------------------------------------------------


class TestExtractBaseName:
    def test_strips_path_suffix_and_handle_prefix(self):
        result = _extract_base_name(
            "handle_list_organizations_internal_v1_organizations_get",
            "/internal/v1/organizations",
            "get",
        )
        assert result == "list_organizations"

    def test_handles_path_with_params(self):
        result = _extract_base_name(
            "handle_get_organization_internal_v1_organizations__organization_id__get",
            "/internal/v1/organizations/{organization_id}",
            "get",
        )
        assert result == "get_organization"

    def test_handles_auth_routes(self):
        result = _extract_base_name(
            "handle_login_auth_login_post",
            "/auth/login",
            "post",
        )
        assert result == "login"

    def test_preserves_name_without_handle_prefix(self):
        result = _extract_base_name(
            "list_things_api_v1_things_get",
            "/api/v1/things",
            "get",
        )
        assert result == "list_things"

    def test_handles_nested_path(self):
        result = _extract_base_name(
            "handle_get_tenant_user_internal_v1_tenant__org_id__users__user_id__get",
            "/internal/v1/tenant/{org_id}/users/{user_id}",
            "get",
        )
        assert result == "get_tenant_user"


# ---------------------------------------------------------------------------
# build_tool_name
# ---------------------------------------------------------------------------


class TestBuildToolName:
    def test_no_conflict_returns_base_name(self):
        result = build_tool_name(
            "handle_login_auth_login_post",
            "/auth/login",
            "post",
            conflicting_names=frozenset(),
        )
        assert result == "login"

    def test_conflict_prefixes_internal(self):
        result = build_tool_name(
            "handle_list_facilities_internal_v1_facilities_get",
            "/internal/v1/facilities",
            "get",
            conflicting_names=frozenset({"list_facilities"}),
        )
        assert result == "internal_list_facilities"

    def test_conflict_prefixes_tenant(self):
        result = build_tool_name(
            "handle_list_facilities_api_v1_facilities_get",
            "/api/v1/facilities",
            "get",
            conflicting_names=frozenset({"list_facilities"}),
        )
        assert result == "tenant_list_facilities"

    def test_no_conflict_when_name_not_in_set(self):
        result = build_tool_name(
            "handle_list_organizations_internal_v1_organizations_get",
            "/internal/v1/organizations",
            "get",
            conflicting_names=frozenset({"list_facilities"}),
        )
        assert result == "list_organizations"


# ---------------------------------------------------------------------------
# build_input_schema
# ---------------------------------------------------------------------------


class TestBuildInputSchema:
    def test_path_params_are_required(self):
        spec: dict[str, Any] = {"components": {"schemas": {}}}
        operation = {
            "parameters": [
                {
                    "name": "organization_id",
                    "in": "path",
                    "required": True,
                    "schema": {"type": "string", "format": "uuid"},
                },
            ],
        }
        schema = build_input_schema(spec, operation)
        assert "organization_id" in schema["properties"]
        assert "organization_id" in schema["required"]
        assert schema["properties"]["organization_id"]["format"] == "uuid"

    def test_query_params_optional_by_default(self):
        spec: dict[str, Any] = {"components": {"schemas": {}}}
        operation = {
            "parameters": [
                {
                    "name": "page",
                    "in": "query",
                    "required": False,
                    "schema": {"type": "integer", "default": 1},
                },
            ],
        }
        schema = build_input_schema(spec, operation)
        assert "page" in schema["properties"]
        assert "page" not in schema.get("required", [])
        assert schema["properties"]["page"]["default"] == 1
        assert "type" not in schema["properties"]["page"]

    def test_query_string_params_keep_type(self):
        spec: dict[str, Any] = {"components": {"schemas": {}}}
        operation = {
            "parameters": [
                {
                    "name": "status",
                    "in": "query",
                    "required": False,
                    "schema": {"type": "string"},
                },
            ],
        }
        schema = build_input_schema(spec, operation)
        assert schema["properties"]["status"]["type"] == "string"

    def test_body_integer_keeps_type(self):
        spec: dict[str, Any] = {"components": {"schemas": {}}}
        operation = {
            "parameters": [],
            "requestBody": {
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {"count": {"type": "integer"}},
                            "required": ["count"],
                        },
                    },
                },
            },
        }
        schema = build_input_schema(spec, operation)
        assert schema["properties"]["count"]["type"] == "integer"

    def test_request_body_properties_merged(self):
        spec: dict[str, Any] = {"components": {"schemas": {}}}
        operation = {
            "parameters": [],
            "requestBody": {
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string"},
                                "email": {"type": "string"},
                            },
                            "required": ["name", "email"],
                        },
                    },
                },
            },
        }
        schema = build_input_schema(spec, operation)
        assert "name" in schema["properties"]
        assert "email" in schema["properties"]
        assert "name" in schema["required"]
        assert "email" in schema["required"]

    def test_resolves_ref_in_request_body(self):
        spec = {
            "components": {
                "schemas": {
                    "CreateItem": {
                        "type": "object",
                        "properties": {
                            "title": {"type": "string"},
                        },
                        "required": ["title"],
                    },
                },
            },
        }
        operation = {
            "parameters": [],
            "requestBody": {
                "content": {
                    "application/json": {
                        "schema": {"$ref": "#/components/schemas/CreateItem"},
                    },
                },
            },
        }
        schema = build_input_schema(spec, operation)
        assert "title" in schema["properties"]
        assert "title" in schema["required"]

    def test_merges_path_query_and_body(self):
        spec: dict[str, Any] = {"components": {"schemas": {}}}
        operation = {
            "parameters": [
                {
                    "name": "org_id",
                    "in": "path",
                    "required": True,
                    "schema": {"type": "string"},
                },
                {
                    "name": "page",
                    "in": "query",
                    "required": False,
                    "schema": {"type": "integer"},
                },
            ],
            "requestBody": {
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {"name": {"type": "string"}},
                            "required": ["name"],
                        },
                    },
                },
            },
        }
        schema = build_input_schema(spec, operation)
        assert "org_id" in schema["properties"]
        assert "page" in schema["properties"]
        assert "name" in schema["properties"]
        assert "org_id" in schema["required"]
        assert "name" in schema["required"]

    def test_always_includes_auth_token_property(self):
        spec: dict[str, Any] = {"components": {"schemas": {}}}
        operation: dict[str, Any] = {}
        schema = build_input_schema(spec, operation)
        assert "auth_token" in schema["properties"]
        assert schema["properties"]["auth_token"]["type"] == "string"
        assert "auth_token" not in schema.get("required", [])


# ---------------------------------------------------------------------------
# create_tool_handler
# ---------------------------------------------------------------------------


class TestCreateToolHandler:
    def test_substitutes_path_params(self):
        client = _make_mock_client()
        handler = create_tool_handler(
            client=client,
            method="get",
            path_template="/orgs/{org_id}/users/{user_id}",
            path_params=["org_id", "user_id"],
            query_params=[],
        )
        handler({"org_id": "aaa", "user_id": "bbb"})
        client.request.assert_called_once_with(
            method="get",
            path="/orgs/aaa/users/bbb",
            params=None,
            json=None,
            auth_token=None,
        )

    def test_separates_query_and_body_params(self):
        client = _make_mock_client()
        handler = create_tool_handler(
            client=client,
            method="post",
            path_template="/orgs",
            path_params=[],
            query_params=["page"],
        )
        handler({"page": 1, "name": "Test"})
        client.request.assert_called_once_with(
            method="post",
            path="/orgs",
            params={"page": 1},
            json={"name": "Test"},
            auth_token=None,
        )

    def test_query_only_when_no_body(self):
        client = _make_mock_client()
        handler = create_tool_handler(
            client=client,
            method="get",
            path_template="/items",
            path_params=[],
            query_params=["status", "page"],
        )
        handler({"status": "active"})
        client.request.assert_called_once_with(
            method="get",
            path="/items",
            params={"status": "active"},
            json=None,
            auth_token=None,
        )

    def test_no_params_passes_none(self):
        client = _make_mock_client()
        handler = create_tool_handler(
            client=client,
            method="get",
            path_template="/health",
            path_params=[],
            query_params=[],
        )
        handler({})
        client.request.assert_called_once_with(
            method="get",
            path="/health",
            params=None,
            json=None,
            auth_token=None,
        )

    def test_passes_auth_token_to_client(self):
        client = _make_mock_client()
        handler = create_tool_handler(
            client=client,
            method="get",
            path_template="/items",
            path_params=[],
            query_params=["page"],
        )
        bearer = "eyJ0eXAiOiJKV1QifQ.test"
        handler({"page": 1, "auth_token": bearer})
        client.request.assert_called_once_with(
            method="get",
            path="/items",
            params={"page": 1},
            json=None,
            auth_token=bearer,
        )


# ---------------------------------------------------------------------------
# register_tools_from_spec
# ---------------------------------------------------------------------------


class TestRegisterToolsFromSpec:
    def test_registers_tool_per_operation(self):
        client = _make_mock_client()
        tools: list[Any] = []
        handlers: dict[str, Any] = {}
        register_tools_from_spec(tools, handlers, MOCK_SPEC, client)

        assert len(tools) == 6
        assert len(handlers) == 6

    def test_tool_names_match_handlers(self):
        client = _make_mock_client()
        tools: list[Any] = []
        handlers: dict[str, Any] = {}
        register_tools_from_spec(tools, handlers, MOCK_SPEC, client)

        tool_names = {tool.name for tool in tools}
        handler_names = set(handlers.keys())
        assert tool_names == handler_names

    def test_conflict_resolution_adds_prefix(self):
        client = _make_mock_client()
        tools: list[Any] = []
        handlers: dict[str, Any] = {}
        register_tools_from_spec(tools, handlers, MOCK_SPEC, client)

        tool_names = {tool.name for tool in tools}
        assert "internal_list_facilities" in tool_names
        assert "tenant_list_facilities" in tool_names
        assert "list_facilities" not in tool_names

    def test_non_conflicting_names_have_no_prefix(self):
        client = _make_mock_client()
        tools: list[Any] = []
        handlers: dict[str, Any] = {}
        register_tools_from_spec(tools, handlers, MOCK_SPEC, client)

        tool_names = {tool.name for tool in tools}
        assert "list_organizations" in tool_names
        assert "login" in tool_names
        assert "get_organization" in tool_names

    def test_skips_non_http_methods(self):
        spec = {
            "paths": {
                "/items": {
                    "get": {
                        "operationId": "handle_list_items_items_get",
                        "summary": "List items",
                    },
                    "parameters": [],
                },
            },
            "components": {"schemas": {}},
        }
        client = _make_mock_client()
        tools: list[Any] = []
        handlers: dict[str, Any] = {}
        register_tools_from_spec(tools, handlers, spec, client)
        assert len(tools) == 1

    def test_skips_operations_without_operation_id(self):
        spec = {
            "paths": {
                "/items": {
                    "get": {
                        "summary": "List items",
                    },
                },
            },
            "components": {"schemas": {}},
        }
        client = _make_mock_client()
        tools: list[Any] = []
        handlers: dict[str, Any] = {}
        register_tools_from_spec(tools, handlers, spec, client)
        assert len(tools) == 0
