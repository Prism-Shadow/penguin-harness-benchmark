"""Check native per-call counts before RRSI uses a Pi or DSH trial total."""

from .tokens import policy_tokens


def verified_total(harness: str, native_total: int, trajectory) -> int | None:
    """Reject partial sums when the driver merged steps with unequal usage coverage."""
    if not isinstance(trajectory, list) or not all(isinstance(event, dict) for event in trajectory):
        return None
    if harness == "pi":
        steps = [event.get("message") for event in trajectory if event.get("type") == "message_end"]
        if not all(isinstance(message, dict) for message in steps):
            return None
        receipts = [message.get("usage") for message in steps if message.get("role") == "assistant"]
    elif harness == "dsh":
        receipts = [event.get("usage") for event in trajectory if event.get("phase") == "step_end"]
    else:
        return native_total

    if not receipts:
        return None
    total = 0
    for usage in receipts:
        if not isinstance(usage, dict):
            return None
        if harness == "dsh":
            # DSH's token meter requires both input and output and treats reasoning
            # tokens as a subset of the output. Separate cache counts can be absent.
            required = (usage.get("inputTokens"), usage.get("outputTokens"))
            if any(type(count) is not int or count < 0 for count in required):
                return None
            reasoning = usage.get("reasoningTokens", 0)
            if type(reasoning) is not int or not 0 <= reasoning <= usage["outputTokens"]:
                return None
        count = policy_tokens(harness, usage)
        if count is None:
            return None
        total += count
    return native_total if total == native_total else None
