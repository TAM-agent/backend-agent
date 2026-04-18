"""
Session management for the Strands irrigation agent.
Stores conversation history per garden_id so the agent remembers context
across multiple requests — equivalent to a short-term memory.
"""

from typing import Any

# In-memory store: garden_id -> list of Strands message dicts
_sessions: dict[str, list[Any]] = {}


def get_messages(garden_id: str) -> list[Any]:
    """Return stored messages for a garden (empty list if no session yet)."""
    return list(_sessions.get(garden_id, []))


def save_messages(garden_id: str, messages: list[Any]) -> None:
    """Persist the agent's message history for a garden."""
    _sessions[garden_id] = list(messages)


def clear_session(garden_id: str) -> None:
    """Reset conversation history for a garden."""
    _sessions.pop(garden_id, None)


def list_active_sessions() -> list[str]:
    """Return all garden IDs that have an active session."""
    return list(_sessions.keys())
