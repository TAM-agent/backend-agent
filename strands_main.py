"""
FastAPI application powered by AWS Strands Agents.

AWS-equivalent of main.py (Google ADK version).
Demonstrates the same irrigation system running on:
  - Amazon Bedrock (Nova Pro or Claude)
  - Strands Agents SDK
  - Custom MCP server (irrigation_mcp_server.py)
  - Per-garden session memory

Run:
    uvicorn strands_main:app --reload --port 8081
"""

import os
import logging
from dotenv import load_dotenv

load_dotenv()
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from strands_agent.agent import chat as agent_chat
from strands_agent.session_store import clear_session, list_active_sessions, get_messages

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Strands Irrigation Agent starting up...")
    logger.info(f"  Model:  {os.getenv('BEDROCK_MODEL_ID', 'us.amazon.nova-pro-v1:0')}")
    logger.info(f"  Region: {os.getenv('AWS_REGION', 'us-east-1')}")
    logger.info(f"  MCP:    {'enabled' if os.getenv('USE_MCP', 'true').lower() == 'true' else 'disabled'}")
    yield
    logger.info("Strands Irrigation Agent shutting down.")


app = FastAPI(
    title="ProtoAI Irrigation — Strands Agents (AWS)",
    description=(
        "Intelligent irrigation system powered by AWS Strands Agents, "
        "Amazon Bedrock, and a custom MCP server."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "http://localhost:3000").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------

class ChatRequest(BaseModel):
    message: str
    personality: str | None = None  # friendly | professional | playful | caring | neutral


class ChatResponse(BaseModel):
    garden_id: str
    message: str
    session_length: int   # number of messages stored in session memory


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "engine": "strands-agents",
        "model": os.getenv("BEDROCK_MODEL_ID", "us.amazon.nova-pro-v1:0"),
        "active_sessions": list_active_sessions(),
    }


@app.post("/api/gardens/{garden_id}/chat", response_model=ChatResponse)
async def chat_endpoint(garden_id: str, request: ChatRequest):
    """Chat with the irrigation agent for a specific garden.

    Session history is preserved per garden_id (memory feature).
    """
    try:
        response_text = agent_chat(
            message=request.message,
            garden_id=garden_id,
            personality=request.personality,
        )
        session_len = len(get_messages(garden_id))
        return ChatResponse(
            garden_id=garden_id,
            message=response_text,
            session_length=session_len,
        )
    except Exception as e:
        logger.error(f"Chat error for garden {garden_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/gardens/{garden_id}/session")
async def reset_session(garden_id: str):
    """Clear the conversation memory for a garden."""
    clear_session(garden_id)
    return {"status": "cleared", "garden_id": garden_id}


@app.get("/api/sessions")
async def list_sessions():
    """List all gardens with active session memory."""
    return {"active_sessions": list_active_sessions()}


# ---------------------------------------------------------------------------
# Quick demo endpoint — calls the agent with a status check prompt
# ---------------------------------------------------------------------------

@app.get("/api/gardens/{garden_id}/status")
async def garden_status_via_agent(garden_id: str):
    """Ask the agent for a garden status summary (no session history needed)."""
    try:
        response_text = agent_chat(
            message=f"Give me a brief status report for garden '{garden_id}'. Check all plants and the water tank.",
            garden_id=f"{garden_id}_status",  # separate session so it doesn't pollute chat
            personality=None,
        )
        return {"garden_id": garden_id, "summary": response_text}
    except Exception as e:
        logger.error(f"Status error for garden {garden_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))
