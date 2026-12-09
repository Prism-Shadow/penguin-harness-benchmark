"""Limit the experiment key to inference on explicitly configured deployments."""

import os
import secrets

from fastapi import HTTPException, Request
from litellm.proxy._types import UserAPIKeyAuth


_MESSAGES_FIELDS = {
    "model", "messages", "tools", "tool_choice", "stream", "max_tokens", "system",
    "temperature", "top_p", "top_k", "stop_sequences", "metadata", "output_config",
    "thinking", "context_management", "service_tier", "cache_control",
}
_RESPONSES_FIELDS = {
    "model", "input", "stream", "tools", "tool_choice", "instructions", "reasoning",
    "parallel_tool_calls", "include", "store", "text", "max_output_tokens",
    "prompt_cache_key", "previous_response_id", "truncation", "temperature", "top_p",
    "metadata", "service_tier", "stream_options", "prompt_cache_retention", "client_metadata",
}


async def check(request: Request, api_key: str) -> UserAPIKeyAuth:
    if not api_key or not secrets.compare_digest(api_key, os.environ["HLE_GATEWAY_KEY"]):
        raise HTTPException(401, "Invalid HLE gateway key")
    path = request.url.path.rstrip("/")
    if request.method != "POST" or path not in {
        "/v1/messages", "/v1/messages/count_tokens", "/v1/responses"
    }:
        raise HTTPException(403, "HLE key is scoped to inference")
    body = await request.json()
    allowed = _RESPONSES_FIELDS if path == "/v1/responses" else _MESSAGES_FIELDS
    if not isinstance(body, dict):
        raise HTTPException(400, "Expected a JSON object")
    if extra := body.keys() - allowed:
        raise HTTPException(400, "Unsupported inference fields: " + ", ".join(sorted(extra)))
    models = [model for model in (os.environ["HLE_GOOGLE_MODEL"], os.environ["HLE_GPT_MODEL"]) if model]
    if body.get("model") not in models:
        raise HTTPException(404, "Model is not configured on this gateway")
    if body["model"] == os.environ["HLE_GPT_MODEL"] and body.get("stop_sequences"):
        raise HTTPException(400, "GPT Responses upstream does not support stop_sequences")
    return UserAPIKeyAuth(api_key=api_key, models=models)
