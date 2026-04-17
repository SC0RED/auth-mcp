"""Authenticated HTTP client for backend API.

Uses the backend's ``/auth/login`` and ``/auth/refresh`` endpoints to obtain
Cognito ID tokens for API Gateway authorization.
"""

from __future__ import annotations

import os
import time
from typing import Any

import httpx

from .discovery import discover_config

# Tokens are refreshed 5 minutes before expiry.
_REFRESH_MARGIN_SECONDS = 300


class ApiClient:
    """HTTP client that authenticates via the backend auth routes."""

    def __init__(self) -> None:
        self._access_token: str | None = None
        self._token_expiry: float = 0
        self._authenticated: bool = False
        self._http: httpx.Client | None = None

    def _get_http(self) -> httpx.Client:
        if self._http is None:
            config = discover_config()
            self._http = httpx.Client(
                base_url=config.api_url,
                timeout=30.0,
            )
        return self._http

    def authenticate(self) -> None:
        """Authenticate with the backend via ``/auth/login`` and store the access token.

        Reads ``APP_USERNAME`` and ``APP_PASSWORD`` from the
        environment.  The httpx client automatically stores the refresh-token
        cookie returned by the backend.
        """
        username = os.environ["APP_USERNAME"]
        password = os.environ["APP_PASSWORD"]

        response = self._get_http().post(
            "/auth/login",
            json={"username": username, "password": password},
        )
        response.raise_for_status()

        data = response.json()["data"]
        self._access_token = data["access_token"]
        self._token_expiry = time.time() + data.get("expires_in", 3600) - _REFRESH_MARGIN_SECONDS
        self._authenticated = True

    def _refresh_token(self) -> bool:
        """Attempt to refresh the access token via ``/auth/refresh``.

        Returns:
            ``True`` if the refresh succeeded, ``False`` otherwise.
        """
        try:
            response = self._get_http().post("/auth/refresh")
            response.raise_for_status()
        except httpx.HTTPStatusError:
            return False

        data = response.json()["data"]
        self._access_token = data["access_token"]
        self._token_expiry = time.time() + data.get("expires_in", 3600) - _REFRESH_MARGIN_SECONDS
        return True

    def _ensure_authenticated(self) -> None:
        """Ensure we have a valid access token, refreshing or re-logging in as needed."""
        if self._access_token and time.time() < self._token_expiry:
            return

        if self._authenticated and self._refresh_token():
            return

        self.authenticate()

    def _build_headers(self) -> dict[str, str]:
        """Build authorization headers with a valid access token."""
        self._ensure_authenticated()
        return {"Authorization": f"Bearer {self._access_token}"}

    def request(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
        auth_token: str | None = None,
    ) -> Any:
        """Execute an HTTP request and return the unwrapped response data.

        Args:
            method: HTTP method (get, post, patch, put, delete).
            path: URL path (may include resolved path parameters).
            params: Query parameters.
            json: JSON request body.
            auth_token: Override the default auth with this Bearer token.

        Returns:
            The unwrapped ``data`` field from the response envelope.
        """
        headers = {"Authorization": f"Bearer {auth_token}"} if auth_token else self._build_headers()
        response = self._get_http().request(
            method=method.upper(),
            url=path,
            params=params,
            json=json,
            headers=headers,
        )
        response.raise_for_status()
        return response.json()["data"]

    def login_user(self, username: str, password: str) -> dict[str, Any]:
        """Authenticate an arbitrary user via ``/auth/login`` and return token info.

        This does **not** update the client's own access token — it isolates
        the returned credentials so the admin session is unaffected.

        Args:
            username: The user's email or username.
            password: The user's password.

        Returns:
            A dict with ``access_token`` and ``expires_in``.
        """
        response = self._get_http().post(
            "/auth/login",
            json={"username": username, "password": password},
        )
        response.raise_for_status()
        data = response.json()["data"]
        return {
            "access_token": data["access_token"],
            "expires_in": data.get("expires_in", 3600),
        }

    def fetch_openapi_spec(self) -> dict[str, Any]:
        """Fetch the OpenAPI specification from the API.

        Returns:
            The parsed OpenAPI specification as a dict.
        """
        response = self._get_http().get(
            "/openapi.json",
            headers=self._build_headers(),
        )
        response.raise_for_status()
        return response.json()
