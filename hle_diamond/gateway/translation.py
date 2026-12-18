"""Normalize native client controls before LiteLLM translates the inference request."""

import os

from fastapi import HTTPException
from litellm.integrations.custom_logger import CustomLogger


class HarnessRequest(CustomLogger):
    async def async_pre_call_hook(self, user_api_key_dict, cache, data, call_type):
        gemini = data.get("model") == os.environ["HLE_GOOGLE_MODEL"]
        messages = call_type == "anthropic_messages"
        if not messages and call_type != "aresponses":
            return
        if gemini and call_type == "aresponses":
            # Codex can send an OpenAI cache-affinity hint. generateContent has
            # no equivalent routing key and LiteLLM rejects it before inference.
            data.pop("prompt_cache_key", None)
        effort = (data.get("output_config" if messages else "reasoning") or {}).get("effort")
        if gemini and effort:
            levels = {"low", "medium", "high"}
            if data["model"] == "gemini-4-hydrogen":
                levels.add("xhigh")
            if effort not in levels:
                raise HTTPException(400, f"This Gemini route supports {', '.join(sorted(levels))}; got {effort!r}")
            # Emit the documented native enum, matching Penguin/Pi/DSH.
            # The proxy accepts extra_body only from this host-side hook.
            data["extra_body"] = {
                "generationConfig": {"thinkingConfig": {"thinkingLevel": effort.upper(), "includeThoughts": True}}
            }
            if effort == "xhigh" and not messages:
                # LiteLLM's Responses adapter validates against its older Google
                # level list. The native value above replaces its generated level.
                data["reasoning"] = {**data["reasoning"], "effort": "high"}
        if messages and effort and (data.get("thinking") or {}).get("type") != "disabled":
            # For a non-Claude model, LiteLLM reads output_config.effort only
            # in adaptive mode. Preserve the level selected by --effort.
            data["thinking"] = {"type": "adaptive"}
            if data.get("model") == os.environ["HLE_GPT_MODEL"] and effort == "max":
                # LiteLLM's Messages-to-Responses translator maps max to high.
                data["extra_body"] = {"reasoning": {"effort": effort}}
        if messages and gemini:
            # Claude adds optional Anthropic cache breakpoints. This Gemini
            # deployment supports generateContent but rejects cachedContents.
            # Only remove cache annotations from the protocol's own blocks.
            data.pop("cache_control", None)
            groups = [data.get("tools"), data.get("system")]
            groups.extend(msg.get("content") for msg in data.get("messages", []))
            for blocks in groups:
                if isinstance(blocks, list):
                    for block in blocks:
                        if isinstance(block, dict):
                            block.pop("cache_control", None)
        return data


hook = HarnessRequest()
