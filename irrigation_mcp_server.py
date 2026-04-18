"""
MCP Server for the Intelligent Irrigation System.

This server exposes irrigation sensor and control tools via the MCP protocol,
allowing any MCP-compatible client (including Strands Agents) to use them.

Run standalone:
    python irrigation_mcp_server.py

The Strands agent (strands_agent/agent.py) connects to this server automatically
when USE_MCP=true.

+1 ticket feature: MCP server integration
"""

import os
import sys
import logging
from datetime import datetime

# Add project root to path so we can import irrigation_agent
sys.path.insert(0, os.path.dirname(__file__))

from mcp.server.fastmcp import FastMCP

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

# ---------------------------------------------------------------------------
# Server setup
# ---------------------------------------------------------------------------

mcp = FastMCP(
    name="irrigation-system",
    instructions=(
        "MCP server for the ProtoAI Intelligent Irrigation System. "
        "Provides sensor readings, garden status, and irrigation control tools."
    ),
)

# ---------------------------------------------------------------------------
# Data layer (reuse the existing simulator)
# ---------------------------------------------------------------------------

USE_FIRESTORE = os.getenv("USE_FIRESTORE", "false").lower() == "true"
_simulator = None

_SIM_DATA_PATH = os.path.join(os.path.dirname(__file__), "irrigation_agent", "simulation_data.json")


def _load_sim_data() -> dict:
    """Load simulation_data.json directly — works without Firestore."""
    import json
    try:
        with open(_SIM_DATA_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        pass
    return {
        "plants": {
            "tomato": {"name": "Tomato", "current_moisture": 45, "garden_id": "garden_1"},
            "basil":  {"name": "Basil",  "current_moisture": 22, "garden_id": "garden_1"},
        },
        "gardens": {
            "garden_1": {"name": "Demo Garden", "personality": "friendly"},
        },
        "water_tank": {"level_percentage": 78, "capacity_liters": 200},
    }


def _sim():
    global _simulator
    if _simulator is None and USE_FIRESTORE:
        try:
            from irrigation_agent.service.firebase_service import FirestoreSimulator
            _simulator = FirestoreSimulator(use_firestore=True)
        except Exception as e:
            logger.warning(f"Simulator unavailable: {e}")
    return _simulator


# ---------------------------------------------------------------------------
# MCP tools — exposed to any MCP client
# ---------------------------------------------------------------------------

@mcp.tool()
def mcp_check_soil_moisture(plant_name: str) -> dict:
    """Read soil moisture level for a specific plant via IoT sensor.

    Args:
        plant_name: Plant name or ID (e.g. 'tomato', 'basil').

    Returns:
        moisture_level (0-100), status, and timestamp.
    """
    sim = _sim()
    try:
        moisture = sim.get_plant_moisture(plant_name) if sim else None
        if moisture is None:
            plant = _load_sim_data().get("plants", {}).get(plant_name, {})
            moisture = plant.get("current_moisture", 50)
        return {
            "plant": plant_name,
            "moisture_level": moisture,
            "status": "success",
            "timestamp": datetime.now().isoformat(),
        }
    except Exception as e:
        return {"plant": plant_name, "status": "error", "error": str(e),
                "timestamp": datetime.now().isoformat()}


@mcp.tool()
def mcp_check_water_tank() -> dict:
    """Read current water tank level.

    Returns:
        level_percentage, capacity_liters, status, and timestamp.
    """
    sim = _sim()
    try:
        tank = sim.get_water_tank_status() if sim else None
        if not tank:
            tank = _load_sim_data().get("water_tank", {})
        return {
            "level_percentage": tank.get("level_percentage", 0),
            "capacity_liters": tank.get("capacity_liters", 0),
            "status": "success",
            "timestamp": datetime.now().isoformat(),
        }
    except Exception as e:
        return {"status": "error", "error": str(e), "timestamp": datetime.now().isoformat()}


@mcp.tool()
def mcp_get_garden_overview(garden_id: str) -> dict:
    """Get a full overview of a garden: plants, moisture levels, and health.

    Args:
        garden_id: The garden identifier.

    Returns:
        Garden name, overall health, plant statuses, critical issues, warnings.
    """
    try:
        data = _load_sim_data()
        garden = data.get("gardens", {}).get(garden_id)
        if not garden:
            return {"status": "error", "error": f"Garden '{garden_id}' not found",
                    "timestamp": datetime.now().isoformat()}

        plants = {k: v for k, v in data.get("plants", {}).items() if v.get("garden_id") == garden_id}

        plant_summaries = {}
        critical = []
        warnings = []
        for pid, pdata in plants.items():
            m = pdata.get("current_moisture")
            plant_summaries[pid] = {
                "name": pdata.get("name", pid),
                "moisture": m,
                "health": _health(m),
            }
            if m is not None:
                if m < 20:
                    critical.append(f"{pid} critically dry ({m}%)")
                elif m < 40:
                    warnings.append(f"{pid} low moisture ({m}%)")
                elif m > 85:
                    warnings.append(f"{pid} possibly overwatered ({m}%)")

        overall = "critical" if critical else ("warning" if warnings else "healthy")
        return {
            "garden_id": garden_id,
            "garden_name": garden.get("name"),
            "personality": garden.get("personality"),
            "overall_health": overall,
            "plant_summaries": plant_summaries,
            "critical_issues": critical,
            "warnings": warnings,
            "total_plants": len(plants),
            "status": "success",
            "timestamp": datetime.now().isoformat(),
        }
    except Exception as e:
        return {"status": "error", "error": str(e), "timestamp": datetime.now().isoformat()}


@mcp.tool()
def mcp_trigger_irrigation(plant_name: str, duration_seconds: int = 30) -> dict:
    """Activate irrigation pump for a plant.

    Args:
        plant_name: Plant name or ID.
        duration_seconds: Pump run duration (max 300 seconds).

    Returns:
        status, plant, duration_seconds, and timestamp.
    """
    duration_seconds = min(duration_seconds, 300)
    sim = _sim()
    try:
        if sim:
            success = sim.trigger_irrigation(plant_name, duration_seconds)
        else:
            success = True  # demo mode
            logger.info(f"[DEMO] Would irrigate {plant_name} for {duration_seconds}s")

        return {
            "plant": plant_name,
            "duration_seconds": duration_seconds,
            "status": "success" if success else "error",
            "simulated": True,
            "timestamp": datetime.now().isoformat(),
        }
    except Exception as e:
        return {"plant": plant_name, "status": "error", "error": str(e),
                "timestamp": datetime.now().isoformat()}


@mcp.tool()
def mcp_list_gardens() -> dict:
    """List all gardens in the system.

    Returns:
        gardens dict and total_gardens count.
    """
    try:
        gardens = _load_sim_data().get("gardens", {})
        return {
            "gardens": gardens,
            "total_gardens": len(gardens),
            "status": "success",
            "timestamp": datetime.now().isoformat(),
        }
    except Exception as e:
        return {"gardens": {}, "status": "error", "error": str(e),
                "timestamp": datetime.now().isoformat()}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _health(moisture) -> str:
    if moisture is None:
        return "unknown"
    if moisture < 20:
        return "critical"
    if moisture < 40:
        return "poor"
    if moisture <= 80:
        return "good"
    return "fair"


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    mcp.run()
