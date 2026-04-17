"""Generate MCP tools dynamically from an OpenAPI specification."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from mcp.types import Tool

if TYPE_CHECKING:
    from collections.abc import Callable

    from .api_client import ApiClient

_VALID_METHODS = frozenset({"get", "post", "put", "patch", "delete"})

_SCHEMA_FIELDS = frozenset({"type", "description", "enum", "default", "format", "items"})


def _resolve_ref(spec: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
    """Resolve a top-level ``$ref`` pointer in the OpenAPI spec."""
    if "$ref" not in schema:
        return schema
    ref_path = schema["$ref"].lstrip("#/").split("/")
    node: Any = spec
    for segment in ref_path:
        node = node[segment]
    return node


def _determine_route_group(path: str) -> str:
    """Determine the route group from the URL path prefix."""
    if path.startswith("/internal/"):
        return "internal"
    if path.startswith("/api/"):
        return "tenant"
    return "auth"


def _extract_base_name(operation_id: str, path: str, method: str) -> str:
    """Extract the base function name from a FastAPI-generated operationId.

    FastAPI generates operationIds like::

        handle_list_organizations_internal_v1_organizations_get

    This strips the path suffix and ``handle_`` prefix to produce::

        list_organizations
    """
    path_suffix = re.sub(r"\W", "_", path) + "_" + method.lower()
    name = operation_id[: -len(path_suffix)] if operation_id.endswith(path_suffix) else operation_id
    if name.startswith("handle_"):
        name = name[7:]
    return name.rstrip("_")


_STRICT_PRIMITIVE_TYPES = frozenset({"integer", "number", "boolean"})


def _pick_schema_fields(
    schema: dict[str, Any],
    *,
    permissive: bool = False,
) -> dict[str, Any]:
    """Keep only MCP-relevant fields from a JSON Schema property.

    Args:
        schema: The raw JSON Schema for a single property.
        permissive: Drop strict primitive types (integer, number, boolean)
            to prevent validation errors when MCP clients send strings.
            Use for path/query params; leave False for request body fields.
    """
    result = {key: value for key, value in schema.items() if key in _SCHEMA_FIELDS}
    if permissive and result.get("type") in _STRICT_PRIMITIVE_TYPES:
        result.pop("type")
    return result


def _merge_body_properties(
    spec: dict[str, Any],
    body_schema: dict[str, Any],
    properties: dict[str, Any],
    required: list[str],
) -> None:
    """Merge request body schema properties into the tool input schema."""
    if "allOf" in body_schema:
        for sub_schema in body_schema["allOf"]:
            resolved = _resolve_ref(spec, sub_schema)
            _merge_body_properties(spec, resolved, properties, required)
        return

    for name, prop_schema in body_schema.get("properties", {}).items():
        resolved = _resolve_ref(spec, prop_schema)
        properties[name] = _pick_schema_fields(resolved)

    for name in body_schema.get("required", []):
        if name not in required:
            required.append(name)


def build_tool_name(
    operation_id: str,
    path: str,
    method: str,
    conflicting_names: frozenset[str],
) -> str:
    """Build a clean MCP tool name from an OpenAPI operation.

    Args:
        operation_id: The OpenAPI operationId.
        path: The URL path template.
        method: The HTTP method.
        conflicting_names: Base names that appear in multiple route groups.

    Returns:
        A unique, human-readable tool name.
    """
    base_name = _extract_base_name(operation_id, path, method)
    if base_name in conflicting_names:
        group = _determine_route_group(path)
        return f"{group}_{base_name}"
    return base_name


def build_input_schema(
    spec: dict[str, Any],
    operation: dict[str, Any],
) -> dict[str, Any]:
    """Build a JSON Schema for tool input from OpenAPI parameters and request body.

    Args:
        spec: The full OpenAPI specification (for ``$ref`` resolution).
        operation: The OpenAPI operation object.

    Returns:
        A JSON Schema dict with merged path, query, and body properties.
    """
    properties: dict[str, Any] = {}
    required: list[str] = []

    for parameter in operation.get("parameters", []):
        resolved = _resolve_ref(spec, parameter)
        if resolved["in"] not in ("path", "query"):
            continue
        name = resolved["name"]
        param_schema = _resolve_ref(spec, resolved.get("schema", {"type": "string"}))
        clean = _pick_schema_fields(param_schema, permissive=True)
        if "description" not in clean and "description" in resolved:
            clean["description"] = resolved["description"]
        properties[name] = clean
        if resolved.get("required", resolved["in"] == "path"):
            required.append(name)

    body_content = operation.get("requestBody", {}).get("content", {}).get("application/json", {})
    body_schema = body_content.get("schema", {})
    if body_schema:
        resolved_body = _resolve_ref(spec, body_schema)
        _merge_body_properties(spec, resolved_body, properties, required)

    properties["auth_token"] = {
        "type": "string",
        "description": "Bearer token to act as a specific user (from login tool). "
        "Omit to use the default admin credentials.",
    }

    schema: dict[str, Any] = {"type": "object", "properties": properties}
    if required:
        schema["required"] = required
    return schema


def create_tool_handler(
    client: ApiClient,
    method: str,
    path_template: str,
    path_params: list[str],
    query_params: list[str],
) -> Callable[[dict[str, Any]], Any]:
    """Create a handler that calls the API for a specific endpoint.

    Args:
        client: The authenticated HTTP client.
        method: HTTP method (get, post, etc.).
        path_template: URL path with ``{param}`` placeholders.
        path_params: Names of path parameters.
        query_params: Names of query parameters.

    Returns:
        A callable that accepts a dict of arguments and returns the API response.
    """

    def handler(arguments: dict[str, Any]) -> Any:
        args = dict(arguments)
        auth_token = args.pop("auth_token", None)

        path = path_template
        for param in path_params:
            path = path.replace(f"{{{param}}}", str(args.pop(param)))

        query: dict[str, Any] = {}
        for param in query_params:
            if param in args:
                query[param] = args.pop(param)

        body = args if args else None
        return client.request(
            method=method,
            path=path,
            params=query or None,
            json=body,
            auth_token=auth_token,
        )

    return handler


def _classify_parameters(
    spec: dict[str, Any],
    operation: dict[str, Any],
) -> tuple[list[str], list[str]]:
    """Classify operation parameters into path and query groups.

    Returns:
        A tuple of (path_param_names, query_param_names).
    """
    path_params: list[str] = []
    query_params: list[str] = []
    for parameter in operation.get("parameters", []):
        resolved = _resolve_ref(spec, parameter)
        if resolved["in"] == "path":
            path_params.append(resolved["name"])
        elif resolved["in"] == "query":
            query_params.append(resolved["name"])
    return path_params, query_params


def register_tools_from_spec(
    tools: list[Tool],
    handlers: dict[str, Callable[[dict[str, Any]], Any]],
    spec: dict[str, Any],
    client: ApiClient,
) -> None:
    """Parse an OpenAPI spec and register an MCP tool for each operation.

    Args:
        tools: List to append ``Tool`` objects to.
        handlers: Dict mapping tool name to handler callable.
        spec: The full OpenAPI specification.
        client: The authenticated HTTP client.
    """
    operations: list[tuple[str, str, dict[str, Any]]] = []
    name_groups: dict[str, set[str]] = {}

    for path, methods in spec.get("paths", {}).items():
        for method, operation in methods.items():
            if method not in _VALID_METHODS:
                continue
            operation_id = operation.get("operationId", "")
            if not operation_id:
                continue
            base_name = _extract_base_name(operation_id, path, method)
            route_group = _determine_route_group(path)
            name_groups.setdefault(base_name, set()).add(route_group)
            operations.append((path, method, operation))

    conflicting = frozenset(name for name, groups in name_groups.items() if len(groups) > 1)

    for path, method, operation in operations:
        operation_id = operation["operationId"]
        tool_name = build_tool_name(operation_id, path, method, conflicting)
        description = operation.get("summary", operation.get("description", ""))
        input_schema = build_input_schema(spec, operation)
        path_params, query_params = _classify_parameters(spec, operation)

        tools.append(
            Tool(
                name=tool_name,
                description=description,
                inputSchema=input_schema,
            ),
        )
        handlers[tool_name] = create_tool_handler(
            client=client,
            method=method,
            path_template=path,
            path_params=path_params,
            query_params=query_params,
        )
