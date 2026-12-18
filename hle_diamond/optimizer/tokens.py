"""Compute the positive policy-token total used by Penguin RRSI's cost rule."""


# Each tuple lists disjoint buckets. Codex and the Penguin adapter already
# include cache hits in input; Pi, DSH and Claude report separate cache buckets.
# Keys for reasoning, prices, cache TTLs and subcategories never add to the sum.
_LAYOUTS = {
    "penguin": (("input_tokens", "output_tokens"), "total_tokens"),
    "codex": (("input_tokens", "output_tokens"), None),
    "pi": (("input", "cacheRead", "cacheWrite", "output"), "totalTokens"),
    "dsh": (("inputTokens", "cacheReadTokens", "cacheWriteTokens", "outputTokens"), "totalTokens"),
    "claude": (("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"), None),
}
_HARBOR = ("n_input_tokens", "n_output_tokens")


def _total(usage, buckets, total_field=None):
    counts = [usage[key] for key in buckets if key in usage]
    if any(type(value) is not int or value < 0 for value in counts):
        return None
    known = sum(counts)
    complete = len(counts) == len(buckets)
    if total_field and total_field in usage:
        reported = usage[total_field]
        if type(reported) is not int or reported < known or (complete and reported != known):
            return None
        # DSH may know the exact billed total even if the provider omitted the
        # cache read/write split. Never infer an omitted bucket as zero.
        return reported or None
    return known if complete and known > 0 else None


def policy_tokens(harness: str, usage: dict, trajectory=None) -> int | None:
    """Return cache-inclusive input + output, or None when the cost is unknown.

    The bridge passes the raw trajectory to check that multi-step native totals
    cover every measured step. A native usage record alone can be checked directly.
    """
    if harness not in _LAYOUTS or not isinstance(usage, dict):
        return None
    buckets, total_field = _LAYOUTS[harness]
    has_native = any(key in usage for key in buckets) or (total_field and total_field in usage)
    has_harbor = any(key in usage for key in _HARBOR)
    if has_native:
        native = _total(usage, buckets, total_field)
        if has_harbor and _total(usage, _HARBOR) != native:
            return None
    else:
        native = _total(usage, _HARBOR)
    if has_native and native is not None and trajectory is not None and harness in ("pi", "dsh"):
        from .receipt_usage import verified_total
        return verified_total(harness, native, trajectory)
    return native
