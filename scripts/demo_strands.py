"""
Quick demo script for the Strands Agents irrigation system.
Run this at the booth to show all three ticket features:

  1. Custom @tool decorators
  2. MCP server integration
  3. Session memory (per-garden)

Usage:
    python scripts/demo_strands.py

Environment variables:
    AWS_REGION          default: us-east-1
    BEDROCK_MODEL_ID    default: us.amazon.nova-pro-v1:0
    USE_MCP             default: true
    USE_SIMULATION      default: true
"""

import os
import sys

# Ensure project root is on path
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

# Use simulation mode so we don't need real IoT hardware
os.environ.setdefault("USE_SIMULATION", "true")
os.environ.setdefault("USE_FIRESTORE", "false")

from strands_agent.agent import chat
from strands_agent.session_store import list_active_sessions, get_messages

GARDEN_ID = "garden_demo"

print("\n" + "=" * 60)
print("  ProtoAI Irrigation — Strands Agents (AWS) Demo")
print("=" * 60)

# ── Feature 1: @tool decorator ──────────────────────────────
print("\n[Feature 1] Custom @tool decorators")
print("  Checking moisture via tool: check_soil_moisture('tomato')")
from strands_agent.tools import check_soil_moisture
result = check_soil_moisture("tomato")
print(f"  → moisture: {result.get('moisture_level')}%  status: {result.get('status')}")

# ── Feature 2 + 3: Agent with MCP + session memory ──────────
print("\n[Feature 2 + 3] Agent call with MCP tools and session memory")

prompts = [
    "What is the current status of the demo garden?",
    "Which plants need irrigation urgently?",
    "How many messages do you remember from our conversation?",
]

for i, prompt in enumerate(prompts, 1):
    print(f"\n  Turn {i}: {prompt}")
    response = chat(prompt, garden_id=GARDEN_ID)
    print(f"  Agent: {response[:300]}{'...' if len(response) > 300 else ''}")

# ── Session memory proof ─────────────────────────────────────
print("\n[Session memory] Messages stored in memory:")
messages = get_messages(GARDEN_ID)
print(f"  {len(messages)} messages stored for '{GARDEN_ID}'")
print(f"  Active sessions: {list_active_sessions()}")

print("\n" + "=" * 60)
print("  Demo complete!")
print("=" * 60 + "\n")
