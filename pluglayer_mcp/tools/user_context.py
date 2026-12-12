"""Per-user memory/context MCP tools."""

import json

from pluglayer_mcp.tools.shared import _client, _compact_error


def _context_update_summary(payload: dict) -> str:
    encoded = json.dumps(payload, separators=(",", ":"), sort_keys=True)
    keys = sorted(str(key) for key in payload.keys())
    key_preview = ", ".join(f"`{key}`" for key in keys[:12]) or "none"
    if len(keys) > 12:
        key_preview += f", and {len(keys) - 12} more"
    return (
        "User context updated. "
        f"Stored {len(encoded.encode('utf-8')):,} bytes across {len(keys)} top-level key(s): {key_preview}. "
        "Use get_user_context() when the full stored value is needed."
    )


def register_user_context_tools(mcp):
    @mcp.tool()
    async def get_user_context() -> str:
        """Load the caller's stored PlugLayer preferences and project mappings, including whether they approved saving context."""
        try:
            data = await _client().get("/v1/plugin/user-context")
            payload = data.get("data", {})
            if not payload:
                return "No stored user context yet."
            return "Stored user context:\n\n```json\n" + json.dumps(payload, indent=2, sort_keys=True) + "\n```"
        except Exception as e:
            return _compact_error("Error loading user context", e)

    @mcp.tool()
    async def update_user_context(context_patch: dict, merge: bool = True) -> str:
        """Save durable PlugLayer preferences and project/app mappings only when the user asked or approved saving. Never store conversation transcripts or secrets."""
        try:
            data = await _client().patch(f"/v1/plugin/user-context?merge={'true' if merge else 'false'}", context_patch)
            payload = data.get("data", {})
            return _context_update_summary(payload)
        except Exception as e:
            return _compact_error("Error updating user context", e)
