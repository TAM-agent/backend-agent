# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Backend agent for an intelligent irrigation system built with **FastAPI** and **Google Gemini ADK**. The system combines IoT sensor data, AI-driven decision-making, and multi-agent orchestration for proactive plant care management.

**Tech Stack**: FastAPI, Python 3.10+, Google Gemini (gemini-2.5-flash/pro), Firestore, WebSocket
**External APIs**: Google Weather, USDA Quick Stats, ElevenLabs (TTS/STT), OpenWeatherMap, Telegram
**Deployment**: Google Cloud Run with Vertex AI integration

## AWS Strands Agents Version (branch: `feature/strands-agents-aws`)

The `strands_agent/` directory contains an AWS-equivalent of the irrigation system using [Strands Agents](https://strandsagents.com) + Amazon Bedrock instead of Google ADK + Vertex AI.

**New files**:
- `strands_agent/tools.py` — tools via `@tool` decorator
- `strands_agent/session_store.py` — per-garden session memory
- `strands_agent/agent.py` — main agent factory with MCP integration
- `irrigation_mcp_server.py` — MCP server exposing irrigation tools (run as subprocess)
- `strands_main.py` — FastAPI app powered by Strands
- `.env.aws.example` — AWS environment template

**Quick start**:
```bash
pip install strands-agents mcp[cli] boto3
cp .env.aws.example .env   # fill in AWS credentials
python scripts/demo_strands.py          # CLI demo
uvicorn strands_main:app --port 8081    # API server
```

**Key env vars**: `AWS_REGION`, `BEDROCK_MODEL_ID`, `USE_MCP`, `USE_SIMULATION`

---

## Commands

### Development
```bash
# Install dependencies (uv preferred, pip also works)
uv sync
# or: pip install -r requirements.txt

# Run locally (development mode with hot reload)
uvicorn main:app --reload --port 8080

# Run in production mode
uvicorn main:app --host 0.0.0.0 --port 8080

# Health check
curl http://localhost:8080/health

# Test Firestore integration
python scripts/test_firestore_endpoints.py
```

### Testing
```bash
# Integration test against Firestore endpoints
python scripts/test_firestore_endpoints.py

# Run any pytest tests (no test suite currently; use for new tests)
USE_SIMULATION=true USE_FIRESTORE=false pytest -v
```

### Deployment
```bash
# Deploy to Cloud Run
gcloud run deploy intelligent-irrigation-agent \
  --source . \
  --region us-east1 \
  --project tam-adk \
  --allow-unauthenticated \
  --memory 512Mi --cpu 1 --timeout 300 \
  --set-env-vars GOOGLE_CLOUD_PROJECT=tam-adk,USE_SIMULATION=true,USE_FIRESTORE=true \
  --set-secrets USDA_QUICKSTATS_API_KEY=usda-quickstats:latest,ELEVENLABS_API_KEY=elevenlabs:latest

# Authenticate for local Firestore access
gcloud auth application-default login

# View logs
gcloud run services logs read intelligent-irrigation-agent \
  --region us-east1 --project tam-adk --limit 100
```

## Architecture

### System Hierarchy

The application uses a hierarchical multi-agent architecture:

```
FastAPI Application (main.py)
  ├── Background Monitoring Loop (30-60s intervals)
  ├── REST API Endpoints (plants, gardens, agriculture, audio)
  └── WebSocket Server (real-time messaging)
      ↓
Agent Hierarchy (irrigation_agent/agent.py)
  ├── irrigation_orchestrator (main coordinator, interactive mode)
  │   ├── sensor_monitor_agent (IoT monitoring)
  │   ├── nutrient_analyzer_agent (plant health)
  │   ├── alert_manager_agent (notifications)
  │   └── optimization_agent (scheduling)
  └── automated_monitoring_workflow (SequentialAgent, continuous monitoring mode)
          ↓
Tools Layer (irrigation_agent/tools/)
  ├── sensors.py (moisture, tank, history)
  ├── control.py (irrigation triggers)
  ├── analysis.py (health assessment)
  ├── notifications.py (alerts)
  ├── gardens.py (garden-scoped operations)
  └── tools_api.py (weather integration)
      ↓
Services Layer (irrigation_agent/service/)
  ├── firebase_service.py (Firestore/JSON simulator)
  ├── weather_service.py (Google Weather API)
  ├── agriculture_service.py (USDA Quick Stats)
  ├── telegram_service.py (notifications)
  ├── tts_service.py & stt_service.py (ElevenLabs)
  ├── audio_service.py (HTTP fallback)
  └── image_service.py (plant analysis)
```

### Key Architectural Patterns

**Multi-Agent Orchestration**: The `irrigation_orchestrator` coordinates 4 specialized sub-agents that each have distinct responsibilities and tools. Agents use Gemini's function calling to gather information and make decisions.

**Simulation Mode**: When `USE_SIMULATION=true`, the system uses `FirestoreSimulator` class instead of real IoT hardware. This allows development/testing without physical sensors. The simulator can read from Firestore collections or fall back to local `simulation_data.json`.

**Garden-Level Abstraction**: Modern API endpoints operate at the garden level (`/api/gardens/{garden_id}`) rather than individual plants. Each garden has a personality setting (friendly/professional/playful/caring/neutral) that affects agent communication style.

**Background Monitoring**: A FastAPI lifespan task runs continuous monitoring every 30-60 seconds, checking all gardens and triggering agent analysis when critical conditions are detected (moisture < 30%).

**Dual Model Strategy**: Uses `gemini-2.5-flash` (worker model) for fast operations and `gemini-2.5-pro` (critic model) for complex analysis. Configured via `AI_MODEL` and `CRITIC_MODEL` environment variables.

## Configuration

### Environment Variables (`.env`)

**Critical Settings**:
```env
# Google Cloud (required for Vertex AI)
GOOGLE_CLOUD_PROJECT=tam-adk
GOOGLE_CLOUD_LOCATION=us-east1
GOOGLE_GENAI_USE_VERTEXAI=True

# AI Models
AI_MODEL=gemini-2.5-pro
CRITIC_MODEL=gemini-2.5-pro

# Operation Mode
USE_SIMULATION=true          # Use simulator instead of real IoT
USE_FIRESTORE=true          # Use Firestore vs local JSON
MONITORING_INTERVAL_SECONDS=30
```

**External APIs** (all optional):
```env
OPENWEATHER_API_KEY=...
GOOGLE_WEATHER_API_KEY=...
USDA_QUICKSTATS_API_KEY=...
ELEVENLABS_API_KEY=...
TELEGRAM_BOT_TOKEN=...
TELEGRAM_CHAT_ID=...
```

**Legacy IoT Settings** (only needed if USE_SIMULATION=false):
```env
RASPBERRY_PI_IP=192.168.1.100
BACKEND_PORT=3000
```

**CORS** (frontend integration):
```env
ALLOWED_ORIGINS=http://localhost:3000,https://app.example.com
ALLOW_CREDENTIALS=false
```

### Configuration Classes

Located in [irrigation_agent/config.py](irrigation_agent/config.py):

- `IrrigationConfiguration`: AI models, retry logic, polling intervals, thresholds
- `IoTConfiguration`: Raspberry Pi endpoints, timeouts, pump duration limits
- `WeatherConfiguration`: API keys, location, forecast days
- `NotificationConfiguration`: Telegram settings, SMTP (optional)

## Key Endpoints

### Modern Garden API

**Garden Management**:
- `GET /api/gardens` - List all gardens
- `GET /api/gardens/status` - All gardens with plant status summaries
- `GET /api/gardens/{garden_id}` - Single garden details
- `POST /api/gardens/{garden_id}/seed` - Create demo garden data

**Plant Operations**:
- `GET /api/gardens/{garden_id}/plants/{plant_id}` - Plant details
- `GET /api/gardens/{garden_id}/plants/{plant_id}/recommendation` - Get irrigation recommendation with reasoning

**Conversational Interface**:
- `POST /api/gardens/{garden_id}/chat` - Natural language chat with context (returns structured JSON with message, plants_summary, suggestions, priority)
- `POST /api/gardens/{garden_id}/advisor` - USDA-integrated recommendations combining garden + agriculture + weather context
- `POST /api/voice/gardens/{garden_id}/talk` - Unified voice interface (STT → chat → TTS)

**Context & Data**:
- `GET /api/gardens/{garden_id}/weather` - Google Weather API for garden location
- `POST /api/gardens/{garden_id}/images/analyze` - Plant health analysis from images

### Agriculture Data (USDA)

- `GET /api/agriculture/yield?commodity=CORN&year=2023&state=IA`
- `GET /api/agriculture/area_planted?commodity=CORN&year=2023&state=IA`
- `GET /api/agriculture/search?commodity_desc=...&year=...&state_alpha=...`

### Audio

- `POST /api/audio/tts` - Text-to-Speech (body: `{"text": "...", "voice_id": "...", "model_id": "eleven_multilingual_v2"}`)
- `POST /api/audio/stt` - Speech-to-Text (multipart/form-data with `file` field)

### WebSocket

- `WebSocket /ws/{device_id}` - Real-time events: `alert`, `agent_decision`, `system_update`, `event`
- Commands: `chat`, `ping`, `request_status`

### Legacy Plant API (flat model)

- `GET /api/plant/{plant_name}/moisture`
- `GET /api/plant/{plant_name}/history?hours=24`
- `GET /api/plant/{plant_name}/health`
- `GET /api/tank` - Water tank status
- `POST /api/irrigate` - Trigger irrigation (body: `{"plant": "tomato", "duration": 30}`)

## Data Models

### Firestore Collections

**gardens/{garden_id}**:
```python
{
  "name": str,
  "personality": "friendly" | "professional" | "playful" | "caring" | "neutral",
  "location": {"latitude": float, "longitude": float},
  "plant_type": str,
  "area_m2": float,
  "created_at": timestamp,
  "last_updated": timestamp
}
```

**plants/{plant_id}**:
```python
{
  "name": str,
  "garden_id": str,
  "species": str,
  "current_moisture": int,  # 0-100
  "health_score": int,      # 1-5
  "last_irrigation": timestamp,
  "history": [{"timestamp": str, "moisture": int, "temperature": float}]
}
```

**chat_sessions/{session_id}**:
```python
{
  "garden_id": str,
  "created_at": timestamp,
  "messages": [
    {"role": "user" | "assistant", "content": str, "timestamp": str, "metadata": dict}
  ]
}
```

**system/water_tank**:
```python
{
  "level_percentage": int,
  "capacity_liters": int,
  "last_updated": timestamp
}
```

### Request Models (Pydantic)

Defined in [main.py](main.py):
- `ChatRequest`: message, history, session_id, include_audio, voice_id, model_id, output_format
- `IrrigationRequest`: plant, duration
- `AdvisorRequest`: commodity, state, year, user_message
- `SeedGardenRequest`: name, personality, latitude, longitude, plant_count, base_moisture, include_history
- `TTSRequest`: text, voice_id, model_id, output_format

## Agent Implementation Details

### Entry Point

[main.py](main.py) is the FastAPI application entry point. The `lifespan` context manager starts a background monitoring task that runs continuously:

```python
async def monitor_system():
    while True:
        gardens_status = get_all_gardens_status()
        for garden_id, garden_data in gardens_status["gardens"].items():
            await process_garden_monitoring(garden_id, garden_data)
        await asyncio.sleep(MONITORING_INTERVAL_SECONDS)
```

### Agent Decision Flow

When critical moisture is detected (< 30%), the system calls `agent_analyze_and_act()`:

1. Build context with current garden/plant status and sensor data
2. Send to Gemini using `AGENT_DECISION_PROMPT` from [prompts/agent_decision.py](prompts/agent_decision.py)
3. Parse JSON response: `{"decision": "regar" | "esperar" | "alerta", "explanation": str, "priority": str}`
4. Execute irrigation if decision is "regar" via `trigger_irrigation()`
5. Send Telegram notification via `send_agent_decision_notification()`
6. Broadcast WebSocket event to connected clients

### System Prompts

Located in [prompts/](prompts/):

- `agent_decision.py`: Irrigation action decisions (JSON output)
- `garden_chat.py`: Conversational chat responses with garden context
- `garden_advisor.py`: USDA-integrated agricultural recommendations
- `websocket_chat.py`: Real-time chat optimized for WebSocket streaming

All prompts include garden personality to customize tone and emojis in responses.

### Sub-Agents

Defined in [irrigation_agent/sub_agents/](irrigation_agent/sub_agents/):

1. **sensor_monitor_agent** ([sensor_monitor.py](irrigation_agent/sub_agents/sensor_monitor.py:1-51)): Real-time IoT monitoring, anomaly detection, data quality assurance
2. **nutrient_analyzer_agent** ([nutrient_analyzer.py](irrigation_agent/sub_agents/nutrient_analyzer.py:1-51)): Plant health assessment, nutrient deficiency diagnosis
3. **alert_manager_agent** ([alert_manager.py](irrigation_agent/sub_agents/alert_manager.py:1-51)): Notification priority classification (CRITICAL/HIGH/MEDIUM/LOW)
4. **optimization_agent** ([optimization_agent.py](irrigation_agent/sub_agents/optimization_agent.py:1-51)): Weather-driven scheduling, resource efficiency (15-25% water savings)

Each agent has:
- Specialized tools for its domain
- Detailed system instructions
- Either worker model (fast) or critic model (complex analysis)

## Service Integrations

### FirestoreSimulator

[irrigation_agent/service/firebase_service.py](irrigation_agent/service/firebase_service.py) provides the `FirestoreSimulator` class that abstracts data access:

- When `USE_FIRESTORE=true`: Reads/writes to actual Firestore collections
- When `USE_FIRESTORE=false`: Falls back to local `simulation_data.json`
- Automatically handles collection structure (`gardens/`, `plants/`, `system/water_tank`)

Key methods: `get_plant_moisture()`, `get_plant_history()`, `get_all_gardens()`, `seed_garden()`, `add_session_message()`

### External APIs

**Weather**: Two implementations:
- OpenWeatherMap ([tools/tools_api.py](irrigation_agent/tools/tools_api.py)) - legacy
- Google Weather API ([service/weather_service.py](irrigation_agent/service/weather_service.py)) - modern, requires lat/long

**USDA Quick Stats** ([service/agriculture_service.py](irrigation_agent/service/agriculture_service.py)): Crop yield, area planted, generic search

**ElevenLabs Audio** ([service/tts_service.py](irrigation_agent/service/tts_service.py), [service/stt_service.py](irrigation_agent/service/stt_service.py)):
- SDK-based (preferred)
- HTTP fallback ([service/audio_service.py](irrigation_agent/service/audio_service.py))
- Default voice: `JBFqnCBsd6RMkjVDRZzb`
- Model: `eleven_multilingual_v2`

**Telegram** ([service/telegram_service.py](irrigation_agent/service/telegram_service.py)):
- Rich HTML formatting with emojis
- Visual moisture bar (🟥🟨🟩⬜)
- Only sends high/critical priority by default

**Plant Image Analysis** ([service/image_service.py](irrigation_agent/service/image_service.py)): Uses Gemini vision for disease detection, health assessment, deficiency diagnosis

## Development Patterns

### Adding a New Tool

1. Define function in appropriate tools file ([irrigation_agent/tools/](irrigation_agent/tools/))
2. Import shared context from `_base.py` (`logger`, `USE_SIMULATION`, `simulator`, config objects)
3. Import in tools module `__init__.py`
4. Register in agent's `function_declarations` list
5. Update agent instructions if needed

Example:
```python
# irrigation_agent/tools/sensors.py
def check_soil_moisture(plant_name: str) -> dict:
    """Reads current soil moisture level."""
    simulator = FirestoreSimulator()
    data = simulator.get_plant_moisture(plant_name)
    return {
        "plant": plant_name,
        "moisture_level": data["moisture"],
        "timestamp": data["timestamp"]
    }
```

### Adding a New Endpoint

1. Define route in [main.py](main.py)
2. Create Pydantic request/response models if needed
3. Use appropriate service layer functions
4. Return structured responses (avoid raw strings)

Example:
```python
@app.get("/api/gardens/{garden_id}/new-feature")
async def new_feature(garden_id: str):
    garden = get_garden(garden_id)
    if garden["status"] == "error":
        raise HTTPException(status_code=404, detail=garden["error"])
    # Process and return
    return {"status": "success", "data": result}
```

### Testing Simulation Mode

Create test data in Firestore or modify `simulation_data.json`:

```json
{
  "gardens": {
    "garden_1": {
      "name": "Mi Jardín",
      "personality": "friendly",
      "location": {"latitude": -33.8688, "longitude": -51.2093}
    }
  },
  "plants": {
    "plant_1": {
      "name": "Tomate Cherry",
      "garden_id": "garden_1",
      "current_moisture": 45,
      "health_score": 4
    }
  }
}
```

## Error Handling

All service functions follow this pattern:

```python
try:
    result = operation()
    return {"status": "success", "data": result}
except Exception as e:
    logger.error(f"Error in operation: {e}")
    return {"status": "error", "error": str(e)}
```

API endpoints convert errors to appropriate HTTP exceptions:
```python
if result["status"] == "error":
    raise HTTPException(status_code=500, detail=result["error"])
```

## Monitoring & Observability

**Health Check**: `GET /health` returns:
```json
{
  "status": "healthy",
  "timestamp": "2025-10-27T15:45:23Z",
  "tools_available": true,
  "config_loaded": true
}
```

**Status Endpoint**: `GET /api/status` provides comprehensive system status including sensor readings, tank level, and recent alerts

**Logs**: Use Cloud Run logs viewer or `gcloud run services logs read`

**WebSocket Events**: Monitor real-time system activity through WebSocket connection

## Garden Personality System

Gardens have configurable personalities that affect agent communication:

- **friendly**: Warm, caring tone with affectionate language
- **professional**: Technical, precise information delivery
- **playful**: Fun, creative messaging with emojis
- **caring**: Compassionate, maternal tone
- **neutral**: Objective, informative style

Personality is stored in garden document and passed to all prompts. Affects notification style, explanation tone, and emoji selection.

## Important Files

**Core Application**:
- [main.py](main.py) - FastAPI app, endpoints, monitoring loop
- [irrigation_agent/agent.py](irrigation_agent/agent.py) - Agent hierarchy definition
- [irrigation_agent/config.py](irrigation_agent/config.py) - Configuration dataclasses

**Tools Layer**:
- [irrigation_agent/tools/sensors.py](irrigation_agent/tools/sensors.py) - Moisture, tank, history
- [irrigation_agent/tools/control.py](irrigation_agent/tools/control.py) - Irrigation triggers
- [irrigation_agent/tools/gardens.py](irrigation_agent/tools/gardens.py) - Garden operations

**Services**:
- [irrigation_agent/service/firebase_service.py](irrigation_agent/service/firebase_service.py) - Data access layer
- [irrigation_agent/service/telegram_service.py](irrigation_agent/service/telegram_service.py) - Notifications

**Utilities**:
- [irrigation_agent/utils/genai_utils.py](irrigation_agent/utils/genai_utils.py) - Gemini client singleton, response parsing

**System Prompts**:
- [prompts/agent_decision.py](prompts/agent_decision.py) - Irrigation decisions
- [prompts/garden_chat.py](prompts/garden_chat.py) - Conversational interface
