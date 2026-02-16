"""T010: Auth validation — Claude SDK access, gh CLI, token TTL check."""

from __future__ import annotations

import base64
import json
import subprocess
import time
from pathlib import Path


def load_claude_settings(settings_path: Path | None = None) -> dict:
    """Load Claude settings from ~/.claude/settings.json."""
    if settings_path is None:
        settings_path = Path.home() / ".claude" / "settings.json"
    if not settings_path.exists():
        return {}
    try:
        return json.loads(settings_path.read_text())
    except (json.JSONDecodeError, OSError):
        return {}


def get_claude_env(settings: dict) -> dict[str, str]:
    """Extract Claude SDK env variables from settings.

    Handles ANTHROPIC_AUTH_TOKEN → ANTHROPIC_API_KEY mapping for Databricks proxy.
    """
    env_settings = settings.get("env", {})
    env: dict[str, str] = {}

    # Direct API key takes priority
    if api_key := env_settings.get("ANTHROPIC_API_KEY"):
        env["ANTHROPIC_API_KEY"] = api_key
    elif auth_token := env_settings.get("ANTHROPIC_AUTH_TOKEN"):
        # Map Databricks proxy token to SDK expected key
        env["ANTHROPIC_API_KEY"] = auth_token

    if base_url := env_settings.get("ANTHROPIC_BASE_URL"):
        env["ANTHROPIC_BASE_URL"] = base_url

    return env


def check_token_ttl(token: str, min_minutes: int = 30) -> str | None:
    """Check JWT token TTL. Returns warning message if expiring soon, None if OK.

    Returns None for non-JWT tokens (opaque tokens skip TTL check).
    """
    parts = token.split(".")
    if len(parts) != 3:
        return None  # Not a JWT — skip TTL check

    try:
        # Decode JWT payload (add padding)
        payload_b64 = parts[1]
        padding = 4 - len(payload_b64) % 4
        if padding != 4:
            payload_b64 += "=" * padding
        payload = json.loads(base64.urlsafe_b64decode(payload_b64))

        exp = payload.get("exp")
        if exp is None:
            return None

        remaining = exp - time.time()
        remaining_min = remaining / 60

        if remaining_min < min_minutes:
            return (
                f"Token will expire in {int(remaining_min)} minutes "
                f"(minimum recommended: {min_minutes} minutes)"
            )
        return None
    except (json.JSONDecodeError, ValueError, UnicodeDecodeError):
        return None  # Can't parse — treat as opaque


def validate_gh_auth() -> bool:
    """Validate GitHub CLI authentication. Returns True if authenticated."""
    try:
        result = subprocess.run(
            ["gh", "auth", "status"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        return result.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False
