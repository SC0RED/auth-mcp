"""CloudFormation stack auto-discovery for infrastructure outputs."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class StackConfig:
    """Discovered infrastructure configuration."""

    api_url: str
    user_pool_id: str = ""
    client_id: str = ""


_config_cache: dict[str, StackConfig] = {}


def discover_config() -> StackConfig:
    """Discover API URL and Cognito config from CloudFormation or env vars.

    Resolution order:
    1. ``APP_API_URL`` alone — fast path (no boto3, no Cognito IDs needed)
    2. All three explicit env vars (API URL + Cognito pool/client)
    3. CloudFormation stack outputs for App-{environment}

    Returns the discovered config, cached for the process lifetime.
    """
    if "default" in _config_cache:
        return _config_cache["default"]

    api_url = os.environ.get("APP_API_URL")
    user_pool_id = os.environ.get("APP_USER_POOL_ID")
    client_id = os.environ.get("APP_CLIENT_ID")

    # Fast path: only the API URL is needed when authenticating via backend routes.
    if api_url and not user_pool_id and not client_id:
        config = StackConfig(api_url=api_url.rstrip("/"))
        _config_cache["default"] = config
        return config

    if api_url and user_pool_id and client_id:
        config = StackConfig(
            api_url=api_url.rstrip("/"),
            user_pool_id=user_pool_id,
            client_id=client_id,
        )
        _config_cache["default"] = config
        return config

    import boto3  # noqa: PLC0415

    environment = os.environ.get("APP_ENVIRONMENT", "development")
    stack_name = f"App-{environment}"

    cloudformation = boto3.client("cloudformation")
    response = cloudformation.describe_stacks(StackName=stack_name)
    outputs = response["Stacks"][0]["Outputs"]

    output_map: dict[str, str] = {output["OutputKey"]: output["OutputValue"] for output in outputs}

    config = StackConfig(
        api_url=(api_url or output_map["ApiEndpointOutput"]).rstrip("/"),
        user_pool_id=user_pool_id or output_map["CognitoUserPoolIdOutput"],
        client_id=client_id or output_map["CognitoAppClientIdOutput"],
    )
    _config_cache["default"] = config
    return config
