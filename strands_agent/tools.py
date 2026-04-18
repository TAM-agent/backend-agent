"""
Custom tools for the Strands irrigation agent.
Each function uses the @tool decorator so Strands can call them as LLM tools.

"""

import os
import json
import logging
from datetime import datetime
from typing import Any

from strands import tool

logger = logging.getLogger(__name__)

# Reuse the same simulation layer from the original Google ADK implementation
USE_SIMULATION = os.getenv("USE_SIMULATION", "true").lower() == "true"
USE_FIRESTORE = os.getenv("USE_FIRESTORE", "false").lower() == "true"

# Lazy-load the simulator so we don't fail on import if deps are missing
_simulator = None


def _get_simulator():
    global _simulator
    if _simulator is None:
        try:
            from irrigation_agent.service.firebase_service import FirestoreSimulator
            _simulator = FirestoreSimulator(use_firestore=USE_FIRESTORE)
        except Exception as e:
            logger.warning(f"Could not load FirestoreSimulator: {e}. Using fallback data.")
    return _simulator


_SIM_DATA_PATH = os.path.join(
    os.path.dirname(__file__), "..", "irrigation_agent", "simulation_data.json"
)


def _load_sim_data() -> dict[str, Any]:
    """Load simulation_data.json, falling back to hardcoded defaults if missing."""
    try:
        with open(_SIM_DATA_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    return {
        "plants": {
            "tomato": {"name": "Tomato", "current_moisture": 45, "health_score": 3, "garden_id": "garden_1"},
            "basil":  {"name": "Basil",  "current_moisture": 22, "health_score": 2, "garden_id": "garden_1"},
        },
        "gardens": {
            "garden_1": {"name": "Demo Garden", "personality": "friendly",
                         "location": {"latitude": -33.45, "longitude": -70.66}},
        },
        "water_tank": {"level_percentage": 78, "capacity_liters": 200},
    }


def _fallback_data() -> dict[str, Any]:
    """Return simulation data (from JSON file or hardcoded defaults)."""
    return _load_sim_data()


# ---------------------------------------------------------------------------
# Sensor tools
# ---------------------------------------------------------------------------

@tool
def check_soil_moisture(plant_name: str) -> dict:
    """Check the current soil moisture level for a specific plant.

    Args:
        plant_name: Name or ID of the plant to read.

    Returns:
        Dictionary with moisture_level (0-100), status, and timestamp.
    """
    sim = _get_simulator()
    try:
        if sim:
            moisture = sim.get_plant_moisture(plant_name)
            if moisture is not None:
                return {
                    "plant": plant_name,
                    "moisture_level": moisture,
                    "timestamp": datetime.now().isoformat(),
                    "status": "success",
                }
        # Fallback
        data = _fallback_data()
        moisture = data["plants"].get(plant_name, {}).get("current_moisture", 50)
        return {
            "plant": plant_name,
            "moisture_level": moisture,
            "timestamp": datetime.now().isoformat(),
            "status": "success",
            "source": "fallback",
        }
    except Exception as e:
        logger.error(f"check_soil_moisture error: {e}")
        return {"plant": plant_name, "status": "error", "error": str(e),
                "timestamp": datetime.now().isoformat()}


@tool
def check_water_tank_level() -> dict:
    """Check the current water tank level.

    Returns:
        Dictionary with level_percentage, capacity_liters, and status.
    """
    sim = _get_simulator()
    try:
        if sim:
            tank = sim.get_water_tank_status()
            if tank:
                return {
                    "level_percentage": tank.get("level_percentage", 0),
                    "capacity_liters": tank.get("capacity_liters", 0),
                    "timestamp": datetime.now().isoformat(),
                    "status": "success",
                }
        data = _fallback_data()["water_tank"]
        return {
            "level_percentage": data["level_percentage"],
            "capacity_liters": data["capacity_liters"],
            "timestamp": datetime.now().isoformat(),
            "status": "success",
            "source": "fallback",
        }
    except Exception as e:
        logger.error(f"check_water_tank_level error: {e}")
        return {"status": "error", "error": str(e), "timestamp": datetime.now().isoformat()}


@tool
def get_sensor_history(plant_name: str, hours: int = 24) -> dict:
    """Retrieve historical moisture readings for a plant.

    Args:
        plant_name: Name or ID of the plant.
        hours: How many hours of history to retrieve (default 24).

    Returns:
        Dictionary with history list, hours_analyzed, and status.
    """
    sim = _get_simulator()
    try:
        history = sim.get_plant_history(plant_name, hours) if sim else []
        return {
            "plant": plant_name,
            "history": history,
            "hours_analyzed": hours,
            "timestamp": datetime.now().isoformat(),
            "status": "success",
        }
    except Exception as e:
        logger.error(f"get_sensor_history error: {e}")
        return {"plant": plant_name, "history": [], "status": "error", "error": str(e),
                "timestamp": datetime.now().isoformat()}


# ---------------------------------------------------------------------------
# Garden tools
# ---------------------------------------------------------------------------

@tool
def get_garden_status(garden_id: str) -> dict:
    """Get the overall health status of a garden and all its plants.

    Args:
        garden_id: The garden identifier.

    Returns:
        Dictionary with garden info, plant statuses, critical issues, and warnings.
    """
    try:
        # Always read from local JSON (FirestoreSimulator.get_garden returns None for local mode)
        data = _fallback_data()
        garden = data.get("gardens", {}).get(garden_id)
        if not garden:
            return {"status": "error", "error": f"Garden '{garden_id}' not found",
                    "timestamp": datetime.now().isoformat()}
        plants = {k: v for k, v in data.get("plants", {}).items() if v.get("garden_id") == garden_id}

        plant_status = {}
        critical_issues = []
        warnings = []

        for pid, pdata in plants.items():
            moisture = pdata.get("current_moisture")
            health = _classify_health(moisture)
            plant_status[pid] = {
                "name": pdata.get("name", pid),
                "moisture": moisture,
                "health": health,
                "last_irrigation": pdata.get("last_irrigation"),
            }
            if moisture is not None:
                if moisture < 20:
                    critical_issues.append(f"{pid} critically dehydrated ({moisture}%)")
                elif moisture < 40:
                    warnings.append(f"{pid} moisture low ({moisture}%)")
                elif moisture > 85:
                    warnings.append(f"{pid} possibly overwatered ({moisture}%)")

        overall = "critical" if critical_issues else ("warning" if warnings else "healthy")
        return {
            "garden_id": garden_id,
            "garden_name": garden.get("name"),
            "personality": garden.get("personality"),
            "overall_health": overall,
            "plant_status": plant_status,
            "critical_issues": critical_issues,
            "warnings": warnings,
            "total_plants": len(plants),
            "status": "success",
            "timestamp": datetime.now().isoformat(),
        }
    except Exception as e:
        logger.error(f"get_garden_status error: {e}")
        return {"status": "error", "error": str(e), "timestamp": datetime.now().isoformat()}


@tool
def list_all_gardens() -> dict:
    """List all available gardens in the system.

    Returns:
        Dictionary with gardens dict and total_gardens count.
    """
    try:
        gardens = _fallback_data().get("gardens", {})
        return {
            "gardens": gardens,
            "total_gardens": len(gardens),
            "status": "success",
            "timestamp": datetime.now().isoformat(),
        }
    except Exception as e:
        logger.error(f"list_all_gardens error: {e}")
        return {"gardens": {}, "total_gardens": 0, "status": "error", "error": str(e),
                "timestamp": datetime.now().isoformat()}


# ---------------------------------------------------------------------------
# Control tools
# ---------------------------------------------------------------------------

@tool
def trigger_irrigation(plant_name: str, duration_seconds: int = 30) -> dict:
    """Activate the irrigation pump for a specific plant.

    Args:
        plant_name: Name or ID of the plant to irrigate.
        duration_seconds: How long to run the pump (default 30, max 300).

    Returns:
        Dictionary with status, plant, duration_seconds, and timestamp.
    """
    MAX_DURATION = 300
    duration_seconds = min(duration_seconds, MAX_DURATION)
    sim = _get_simulator()
    try:
        if sim:
            success = sim.trigger_irrigation(plant_name, duration_seconds)
            return {
                "plant": plant_name,
                "duration_seconds": duration_seconds,
                "status": "success" if success else "error",
                "simulated": True,
                "timestamp": datetime.now().isoformat(),
            }
        # Demo mode without simulator
        logger.info(f"[DEMO] Would irrigate {plant_name} for {duration_seconds}s")
        return {
            "plant": plant_name,
            "duration_seconds": duration_seconds,
            "status": "success",
            "simulated": True,
            "demo": True,
            "timestamp": datetime.now().isoformat(),
        }
    except Exception as e:
        logger.error(f"trigger_irrigation error: {e}")
        return {"plant": plant_name, "status": "error", "error": str(e),
                "timestamp": datetime.now().isoformat()}


# ---------------------------------------------------------------------------
# Analysis tools
# ---------------------------------------------------------------------------

@tool
def analyze_plant_health(garden_id: str, plant_id: str) -> dict:
    """Analyze plant health and generate an irrigation recommendation.

    Args:
        garden_id: The garden identifier.
        plant_id: The plant identifier within the garden.

    Returns:
        Dictionary with health assessment, recommendation, and reasoning.
    """
    try:
        data = _fallback_data()
        plant = data.get("plants", {}).get(plant_id)

        if not plant:
            return {"status": "error", "error": "Plant not found",
                    "timestamp": datetime.now().isoformat()}

        moisture = plant.get("current_moisture", 0)
        health = _classify_health(moisture)

        if moisture < 20:
            recommendation = "IRRIGATE_IMMEDIATELY"
            reasoning = f"Critical moisture level ({moisture}%). Plant is severely dehydrated."
        elif moisture < 40:
            recommendation = "IRRIGATE_SOON"
            reasoning = f"Low moisture ({moisture}%). Schedule irrigation within 2 hours."
        elif moisture > 85:
            recommendation = "REDUCE_WATERING"
            reasoning = f"High moisture ({moisture}%). Risk of root rot. Skip next irrigation."
        else:
            recommendation = "MONITOR"
            reasoning = f"Moisture is optimal ({moisture}%). No action needed."

        return {
            "garden_id": garden_id,
            "plant_id": plant_id,
            "plant_name": plant.get("name", plant_id),
            "current_moisture": moisture,
            "health": health,
            "recommendation": recommendation,
            "reasoning": reasoning,
            "status": "success",
            "timestamp": datetime.now().isoformat(),
        }
    except Exception as e:
        logger.error(f"analyze_plant_health error: {e}")
        return {"status": "error", "error": str(e), "timestamp": datetime.now().isoformat()}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _classify_health(moisture) -> str:
    if moisture is None:
        return "unknown"
    if moisture < 20:
        return "critical"
    if moisture < 40:
        return "poor"
    if moisture <= 80:
        return "good"
    return "fair"


# Exported list for use in the agent
ALL_TOOLS = [
    check_soil_moisture,
    check_water_tank_level,
    get_sensor_history,
    get_garden_status,
    list_all_gardens,
    trigger_irrigation,
    analyze_plant_health,
]
