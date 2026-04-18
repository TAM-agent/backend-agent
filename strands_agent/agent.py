"""
Main Strands Agent for the Intelligent Irrigation System.

Features demonstrated for the competition:
  - Custom @tool tools (see tools.py)
  - MCP server integration (irrigation_mcp_server.py via MCPClient)
  - Session management (session_store.py)
"""

import os
import logging
from contextlib import contextmanager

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
# MCP client (optional — connects to irrigation_mcp_server.py)
# ---------------------------------------------------------------------------

MCP_SERVER_PATH = os.path.join(os.path.dirname(__file__), "..", "irrigation_mcp_server.py")
USE_MCP = os.getenv("USE_MCP", "true").lower() == "true"

_mcp_client = None


def _get_mcp_client():
    """Lazily create the MCP client that connects to our irrigation MCP server."""
    global _mcp_client
    if _mcp_client is None and USE_MCP:
        try:
            from strands.tools.mcp import MCPClient
            from mcp import stdio_client, StdioServerParameters
            import sys

            server_params = StdioServerParameters(
                command=sys.executable,
                args=[MCP_SERVER_PATH],
                env={"USE_SIMULATION": "true", "USE_FIRESTORE": "false"},
            )
            _mcp_client = MCPClient(lambda: stdio_client(server_params))
            logger.info("MCP client created for irrigation_mcp_server")
        except Exception as e:
            logger.warning(f"Could not create MCP client: {e}. Falling back to direct tools only.")
    return _mcp_client


# ---------------------------------------------------------------------------
# Agent factory
# ---------------------------------------------------------------------------

def create_agent(garden_id: str | None = None, personality: str | None = None) -> Agent:
    """Create a Strands Agent with session memory + optional MCP tools.

    Args:
        garden_id: Garden identifier for loading session history.
        personality: Garden personality string that shapes the system prompt.

    Returns:
        A configured Strands Agent instance.
    """
    model = _get_model()
    tools = list(ALL_TOOLS)  # direct @tool functions

    # Append MCP tools if the server is available (+1 ticket)
    mcp_client = _get_mcp_client()
    if mcp_client:
        try:
            mcp_tools = mcp_client.list_tools_sync()
            tools.extend(mcp_tools)
            logger.info(f"Loaded {len(mcp_tools)} tools from MCP server")
        except Exception as e:
            logger.warning(f"MCP tool listing failed: {e}")

    # Load session history (+1 ticket)
    messages = get_messages(garden_id) if garden_id else []

    agent = Agent(
        model=model,
        tools=tools,
        system_prompt=_get_system_prompt(personality),
        messages=messages,
    )
    return agent


# ---------------------------------------------------------------------------
# Convenience chat function
# ---------------------------------------------------------------------------

def chat(message: str, garden_id: str = "default", personality: str | None = None) -> str:
    """Send a message to the irrigation agent and return the response.

    Session history for `garden_id` is loaded before the call and saved after.

    Args:
        message: User message.
        garden_id: Used to scope session memory per garden.
        personality: Optional personality override.

    Returns:
        The agent's text response.
    """
    agent = create_agent(garden_id=garden_id, personality=personality)
    response = agent(message)
    save_messages(garden_id, agent.messages)
    return str(response)
