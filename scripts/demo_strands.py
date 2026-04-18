"""
Quick demo script for the Strands Agents irrigation system.
Shows all three ticket features:

  1. Custom @tool decorators
  2. MCP server integration
  3. Session memory (per-garden)

Usage:
    python scripts/demo_strands.py              # full demo (needs AWS credentials)
    python scripts/demo_strands.py --tools-only # show tools without calling Bedrock

AWS credentials: run `aws configure` or set AWS_ACCESS_KEY_ID + AWS_SECRET_ACCESS_KEY
"""

import os
import sys

# Project root on path
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env"))

os.environ.setdefault("USE_SIMULATION", "true")
os.environ.setdefault("USE_FIRESTORE", "false")

TOOLS_ONLY = "--tools-only" in sys.argv
GARDEN_ID = "garden_1"

print("\n" + "=" * 60)
print("  ProtoAI Irrigation — Strands Agents (AWS) Demo")
print("=" * 60)

# ── Feature 1: @tool decorator ──────────────────────────────────────────────
print("\n[Feature 1] Custom @tool decorators\n")

from strands_agent.tools import (
    check_soil_moisture, check_water_tank_level,
    get_garden_status, analyze_plant_health, ALL_TOOLS,
)

tomato = check_soil_moisture("tomato")
lettuce = check_soil_moisture("lettuce")
tank = check_water_tank_level()
garden = get_garden_status("garden_1")
analysis = analyze_plant_health("garden_1", "lettuce")

print(f"  Tools registered: {len(ALL_TOOLS)}")
print(f"  tomato moisture : {tomato['moisture_level']}%")
print(f"  lettuce moisture: {lettuce['moisture_level']}%  -> {analysis['recommendation']}")
print(f"  water tank      : {tank['level_percentage']}%")
print(f"  garden health   : {garden['overall_health'].upper()}")
print(f"  critical issues : {garden['critical_issues']}")

# ── Feature 2: MCP server ────────────────────────────────────────────────────
print("\n[Feature 2] MCP server (irrigation_mcp_server.py)\n")
try:
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "mcp_server",
        os.path.join(os.path.dirname(os.path.dirname(__file__)), "irrigation_mcp_server.py")
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    tools = list(mod.mcp._tool_manager._tools.keys())
    print(f"  MCP server tools: {tools}")
except Exception as e:
    print(f"  MCP server check failed: {e}")

if TOOLS_ONLY:
    print("\n[--tools-only mode] Skipping Bedrock agent calls.")
    print("  To run the full demo, configure AWS credentials:")
    print("    aws configure")
    print("  or set: AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_REGION")
    print("\n" + "=" * 60)
    print("  Demo complete!")
    print("=" * 60 + "\n")
    sys.exit(0)

# ── Feature 2 + 3: Agent with MCP + session memory ──────────────────────────
print("\n[Feature 2 + 3] Agent with MCP tools + session memory\n")

from strands_agent.agent import chat
from strands_agent.session_store import list_active_sessions, get_messages

prompts = [
    "What is the current status of the demo garden? Check all plants.",
    "Which plants need irrigation urgently? Should I irrigate now?",
    "What did I ask you in my first message?",   # tests session memory
]

for i, prompt in enumerate(prompts, 1):
    print(f"  Turn {i}: {prompt}")
    try:
        response = chat(prompt, garden_id=GARDEN_ID)
        preview = response[:300] + ("..." if len(response) > 300 else "")
        print(f"  Agent: {preview}\n")
    except Exception as e:
        err = str(e)
        if "NoCredentialsError" in err or "Unable to locate credentials" in err:
            print("  ✗ AWS credentials not configured.")
            print("    Run: aws configure")
            print("    Or set: AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_REGION")
            print("    Re-run with --tools-only to see the tools demo without AWS.\n")
            break
        print(f"  ✗ Error: {err}\n")
        break

# ── Session memory proof ─────────────────────────────────────────────────────
print("[Feature 3] Session memory\n")
messages = get_messages(GARDEN_ID)
print(f"  Messages stored for '{GARDEN_ID}': {len(messages)}")
print(f"  Active sessions: {list_active_sessions()}")

print("\n" + "=" * 60)
print("  Demo complete!")
print("=" * 60 + "\n")
