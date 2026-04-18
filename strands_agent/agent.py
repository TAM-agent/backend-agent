"""
Main Strands Agent for the Intelligent Irrigation System.

Features demonstrated:
  - Custom @tool tools (see tools.py)
  - MCP server integration (irrigation_mcp_server.py via MCPClient)
  - Session management (session_store.py)
"""

import os
import sys
import logging

from strands import Agent
from strands.models import BedrockModel

from .tools import ALL_TOOLS
from .session_store import get_messages, save_messages

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Model configuration
# ---------------------------------------------------------------------------

AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
BEDROCK_MODEL_ID = os.getenv(
    "BEDROCK_MODEL_ID",
    "us.amazon.nova-pro-v1:0",   # Amazon Nova Pro — fast + cheap for demos
    # Alternatives: "anthropic.claude-3-5-sonnet-20241022-v2:0"
)

_model = None


def _get_model() -> BedrockModel:
    global _model
    if _model is None:
        _model = BedrockModel(
            model_id=BEDROCK_MODEL_ID,
            region_name=AWS_REGION,
        )
    return _model


# ---------------------------------------------------------------------------
# System prompt
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """You are an intelligent irrigation assistant for the ProtoAI garden management system.
You help users monitor and manage their plants by checking sensor data, analyzing plant health,
and triggering irrigation when needed.

Guidelines:
- Always check sensor data before making recommendations.
- If moisture is below 30%, recommend immediate irrigation.
- If water tank is below 20%, warn the user before triggering irrigation.
- Be concise and actionable. Include moisture percentages and timestamps in your responses.
- You can trigger irrigation autonomously if the situation is critical, but always inform the user.
"""


def _get_system_prompt(garden_personality: str | None = None) -> str:
    if not garden_personality:
        return SYSTEM_PROMPT
    personality_extras = {
        "friendly":     "Use warm, caring language. Add encouraging words.",
        "professional": "Be technical and precise. Use metrics and data.",
        "playful":      "Be fun and creative. Use plant puns when appropriate.",
        "caring":       "Be compassionate and nurturing in your tone.",
        "neutral":      "Be objective and informative.",
    }
    extra = personality_extras.get(garden_personality, "")
    return SYSTEM_PROMPT + f"\nPersonality style: {extra}"


# ---------------------------------------------------------------------------
# MCP client factory
# MCPClient must wrap BOTH tool listing AND the agent call in the same context.
# ---------------------------------------------------------------------------

MCP_SERVER_PATH = os.path.join(os.path.dirname(__file__), "..", "irrigation_mcp_server.py")
USE_MCP = os.getenv("USE_MCP", "true").lower() == "true"


def _make_mcp_client():
    """Create a fresh MCPClient. Must be used as a context manager per call."""
    if not USE_MCP:
        return None
    try:
        from strands.tools.mcp import MCPClient
        from mcp import stdio_client, StdioServerParameters

        server_params = StdioServerParameters(
            command=sys.executable,
            args=[MCP_SERVER_PATH],
            env={"USE_SIMULATION": "true", "USE_FIRESTORE": "false"},
        )
        return MCPClient(lambda: stdio_client(server_params))
    except Exception as e:
        logger.warning(f"Could not create MCP client: {e}")
        return None


# ---------------------------------------------------------------------------
# Convenience chat function
# ---------------------------------------------------------------------------

def chat(message: str, garden_id: str = "default", personality: str | None = None) -> str:
    """Send a message to the irrigation agent and return the response.

    Session history for `garden_id` is loaded before the call and saved after.
    The MCP client context is opened and closed within this single call.

    Args:
        message: User message.
        garden_id: Used to scope session memory per garden.
        personality: Optional personality override.

    Returns:
        The agent's text response.
    """
    model = _get_model()
    messages = get_messages(garden_id)
    system_prompt = _get_system_prompt(personality)

    mcp_client = _make_mcp_client()

    if mcp_client:
        # MCP context manager must wrap both list_tools_sync AND agent call
        with mcp_client:
            mcp_tools = mcp_client.list_tools_sync()
            logger.info(f"Loaded {len(mcp_tools)} MCP tools")
            all_tools = list(ALL_TOOLS) + mcp_tools
            agent = Agent(
                model=model,
                tools=all_tools,
                system_prompt=system_prompt,
                messages=messages,
            )
            response = agent(message)
    else:
        agent = Agent(
            model=model,
            tools=list(ALL_TOOLS),
            system_prompt=system_prompt,
            messages=messages,
        )
        response = agent(message)

    save_messages(garden_id, agent.messages)
    return str(response)
