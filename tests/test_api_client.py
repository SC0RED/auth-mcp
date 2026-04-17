"""Tests for the ApiClient authentication and request flow."""

from __future__ import annotations

import time
from unittest.mock import MagicMock, patch

import httpx

from auth_mcp.api_client import ApiClient


def _mock_login_response(
    access_token="tok_admin",
    expires_in=3600,
    status_code=200,
):
    resp = MagicMock(spec=httpx.Response)
    resp.status_code = status_code
    resp.json.return_value = {
        "data": {"access_token": access_token, "expires_in": expires_in},
    }
    resp.raise_for_status = MagicMock()
    return resp


def _mock_refresh_response(access_token="tok_refreshed", expires_in=3600):
    resp = MagicMock(spec=httpx.Response)
    resp.status_code = 200
    resp.json.return_value = {
        "data": {"access_token": access_token, "expires_in": expires_in},
    }
    resp.raise_for_status = MagicMock()
    return resp


def _make_client_with_mock_http():
    client = ApiClient()
    mock_http = MagicMock(spec=httpx.Client)
    client._http = mock_http
    return client, mock_http


class TestAuthenticate:
    @patch.dict("os.environ", {"APP_USERNAME": "admin", "APP_PASSWORD": "pass123"})
    def test_authenticate_calls_auth_login(self):
        client, mock_http = _make_client_with_mock_http()
        mock_http.post.return_value = _mock_login_response()

        client.authenticate()

        mock_http.post.assert_called_once_with(
            "/auth/login",
            json={"username": "admin", "password": "pass123"},
        )
        assert client._access_token == "tok_admin"
        assert client._authenticated is True

    @patch.dict("os.environ", {"APP_USERNAME": "admin", "APP_PASSWORD": "pass123"})
    def test_authenticate_stores_expiry(self):
        client, mock_http = _make_client_with_mock_http()
        mock_http.post.return_value = _mock_login_response(expires_in=7200)

        before = time.time()
        client.authenticate()

        assert client._token_expiry >= before + 7200 - 300 - 1
        assert client._token_expiry <= before + 7200 - 300 + 1


class TestEnsureAuthenticated:
    @patch.dict("os.environ", {"APP_USERNAME": "admin", "APP_PASSWORD": "pass123"})
    def test_skips_when_token_is_fresh(self):
        client, mock_http = _make_client_with_mock_http()
        client._access_token = "tok_valid"
        client._token_expiry = time.time() + 9999

        client._ensure_authenticated()

        mock_http.post.assert_not_called()

    @patch.dict("os.environ", {"APP_USERNAME": "admin", "APP_PASSWORD": "pass123"})
    def test_tries_refresh_before_re_login(self):
        client, mock_http = _make_client_with_mock_http()
        client._access_token = "tok_expired"
        client._token_expiry = 0
        client._authenticated = True

        mock_http.post.return_value = _mock_refresh_response()

        client._ensure_authenticated()

        mock_http.post.assert_called_once_with("/auth/refresh")
        assert client._access_token == "tok_refreshed"

    @patch.dict("os.environ", {"APP_USERNAME": "admin", "APP_PASSWORD": "pass123"})
    def test_falls_back_to_login_on_refresh_failure(self):
        client, mock_http = _make_client_with_mock_http()
        client._access_token = "tok_expired"
        client._token_expiry = 0
        client._authenticated = True

        refresh_resp = MagicMock(spec=httpx.Response)
        refresh_resp.status_code = 401
        refresh_resp.raise_for_status.side_effect = httpx.HTTPStatusError(
            "Unauthorized",
            request=MagicMock(),
            response=refresh_resp,
        )

        login_resp = _mock_login_response(access_token="tok_relogin")

        mock_http.post.side_effect = [refresh_resp, login_resp]

        client._ensure_authenticated()

        assert client._access_token == "tok_relogin"
        assert mock_http.post.call_count == 2


class TestRefreshToken:
    def test_returns_false_on_http_error(self):
        client, mock_http = _make_client_with_mock_http()

        error_resp = MagicMock(spec=httpx.Response)
        error_resp.status_code = 401
        error_resp.raise_for_status.side_effect = httpx.HTTPStatusError(
            "Unauthorized",
            request=MagicMock(),
            response=error_resp,
        )
        mock_http.post.return_value = error_resp

        assert client._refresh_token() is False

    def test_returns_true_and_updates_token_on_success(self):
        client, mock_http = _make_client_with_mock_http()
        mock_http.post.return_value = _mock_refresh_response(access_token="tok_new")

        assert client._refresh_token() is True
        assert client._access_token == "tok_new"


class TestLoginUser:
    def test_does_not_update_access_token(self):
        client, mock_http = _make_client_with_mock_http()
        client._access_token = "tok_admin"

        mock_http.post.return_value = _mock_login_response(access_token="tok_user")

        result = client.login_user("user@example.com", "userpass")

        assert result["access_token"] == "tok_user"
        assert client._access_token == "tok_admin"

    def test_returns_expected_keys(self):
        client, mock_http = _make_client_with_mock_http()

        mock_http.post.return_value = _mock_login_response(
            access_token="tok_user",
            expires_in=1800,
        )

        result = client.login_user("user@example.com", "userpass")

        assert result == {"access_token": "tok_user", "expires_in": 1800}


class TestRequest:
    @patch.dict("os.environ", {"APP_USERNAME": "admin", "APP_PASSWORD": "pass123"})
    def test_uses_auth_token_override(self):
        client, mock_http = _make_client_with_mock_http()

        api_resp = MagicMock(spec=httpx.Response)
        api_resp.json.return_value = {"data": {"id": "123"}}
        api_resp.raise_for_status = MagicMock()
        mock_http.request.return_value = api_resp

        result = client.request("GET", "/api/v1/users", auth_token="tok_override")

        mock_http.request.assert_called_once()
        call_kwargs = mock_http.request.call_args
        assert call_kwargs.kwargs["headers"] == {"Authorization": "Bearer tok_override"}
        assert result == {"id": "123"}

    @patch.dict("os.environ", {"APP_USERNAME": "admin", "APP_PASSWORD": "pass123"})
    def test_uses_default_auth_when_no_override(self):
        client, mock_http = _make_client_with_mock_http()
        client._access_token = "tok_admin"
        client._token_expiry = time.time() + 9999

        api_resp = MagicMock(spec=httpx.Response)
        api_resp.json.return_value = {"data": {"id": "456"}}
        api_resp.raise_for_status = MagicMock()
        mock_http.request.return_value = api_resp

        result = client.request("GET", "/api/v1/users")

        call_kwargs = mock_http.request.call_args
        assert call_kwargs.kwargs["headers"] == {"Authorization": "Bearer tok_admin"}
        assert result == {"id": "456"}
