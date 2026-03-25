"""
controller.py — Decision / Control Logic
==========================================
PURPOSE:
    This is the "brain" of the control loop — the DECIDE stage.
    It compares actual sensor readings (temperature, humidity) against
    target setpoints and returns a dict of relay commands:
        {"fan": True/False, "heater": True/False, ...}

    The apply_decisions() function then pushes those commands to the
    RelayManager, but ONLY for auto-controlled relays (0–3).
    Relays 4–7 are left untouched — those are manual (user-controlled
    via the HMI relay popup).

DATA FLOW:
    main.py calls:
        1. actions = decide(temp, humidity)          ← compare vs targets
        2. apply_decisions(relay_mgr, actions)        ← push to relays

LOGIC:
    - temp > temp_max   → fan ON        (cool down)
    - temp < temp_min   → heater ON     (warm up)
    - humidity > hum_max → exhaust ON   (vent moisture)
    - humidity < hum_min → humidifier ON (add moisture)
    - Otherwise          → relay OFF

DEPENDENCIES:
    No hardware imports. Pure logic module.
    Receives data from main.py, sends commands to relays.py.
"""


# ╔═══════════════════════════════════════════════════════════════════════╗
# ║  >>> CHANGE THESE: ENVIRONMENT TARGET SETPOINTS <<<                 ║
# ╠═══════════════════════════════════════════════════════════════════════╣
# ║  These define when the controller turns relays ON or OFF.           ║
# ║  Adjust to match your grow environment, plant type, or shelf use.   ║
# ║                                                                     ║
# ║  temp_max:     °C — fan turns ON above this (too hot)               ║
# ║  temp_min:     °C — heater turns ON below this (too cold)           ║
# ║  humidity_max: %  — exhaust fan turns ON above this (too humid)     ║
# ║  humidity_min: %  — humidifier turns ON below this (too dry)        ║
# ╚═══════════════════════════════════════════════════════════════════════╝
TARGETS = {
    "temp_max":     28.0,   # <<< CHANGE — fan activates above this temp (°C)
    "temp_min":     18.0,   # <<< CHANGE — heater activates below this temp (°C)
    "humidity_max": 70.0,   # <<< CHANGE — exhaust activates above this humidity (%)
    "humidity_min": 40.0,   # <<< CHANGE — humidifier activates below this humidity (%)
}


# ╔═══════════════════════════════════════════════════════════════════════╗
# ║  >>> CHANGE THESE: RELAY INDEX ASSIGNMENTS <<<                      ║
# ╠═══════════════════════════════════════════════════════════════════════╣
# ║  Maps each auto-controlled device name to a relay index (0–7).     ║
# ║  These MUST match the physical wiring on your relay board.          ║
# ║                                                                     ║
# ║  Example: if your exhaust fan is wired to relay 5 (index 4),       ║
# ║           change "exhaust": 2  →  "exhaust": 4                     ║
# ║                                                                     ║
# ║  Relays NOT listed here are "manual" — controlled only by the HMI  ║
# ║  relay popup buttons. The controller will never touch them.         ║
# ║                                                                     ║
# ║  Index 0 = relay 1 in the HMI, index 7 = relay 8.                  ║
# ╚═══════════════════════════════════════════════════════════════════════╝
RELAY_ASSIGNMENTS = {
    "fan":        0,   # <<< CHANGE — relay index for cooling fan
    "heater":     1,   # <<< CHANGE — relay index for heater
    "exhaust":    2,   # <<< CHANGE — relay index for exhaust/ventilation fan
    "humidifier": 3,   # <<< CHANGE — relay index for humidifier/mister
    # Relays 4–7: manual / shelf-specific / spare — not auto-controlled
}


def decide(temp, humidity, targets=None):
    """
    Compare actual sensor readings against target setpoints.

    This is pure logic — no hardware interaction. It just returns
    a dict saying what SHOULD be on/off. apply_decisions() actually
    sends the commands to the relays.

    Args:
        temp:     current temperature in °C (from sensors.py)
        humidity: current humidity in % (from sensors.py)
        targets:  optional override dict (defaults to TARGETS above)

    Returns:
        dict: {
            "fan":        True/False,   — should the fan relay be ON?
            "heater":     True/False,   — should the heater relay be ON?
            "exhaust":    True/False,   — should the exhaust relay be ON?
            "humidifier": True/False,   — should the humidifier relay be ON?
        }
    """
    t = targets or TARGETS
    return {
        "fan":        temp > t["temp_max"],         # Too hot → fan ON
        "heater":     temp < t["temp_min"],          # Too cold → heater ON
        "exhaust":    humidity > t["humidity_max"],   # Too humid → exhaust ON
        "humidifier": humidity < t["humidity_min"],   # Too dry → humidifier ON
    }


def apply_decisions(relay_mgr, decisions):
    """
    Push the output of decide() to the RelayManager.

    IMPORTANT: This ONLY controls relays listed in RELAY_ASSIGNMENTS (0–3).
    It will never touch relays 4–7. Those remain under manual HMI control.

    How it works:
        For each device in the decisions dict, look up its relay index
        in RELAY_ASSIGNMENTS, then call relay_mgr.set(index, state).
        relay_mgr.set() handles the GPIO pin + I2C sync.

    Args:
        relay_mgr:  RelayManager instance (from relays.py)
        decisions:  dict from decide() — {device_name: True/False}
    """
    for name, state in decisions.items():
        idx = RELAY_ASSIGNMENTS.get(name)  # Look up relay index for this device
        if idx is not None:
            # Only set if this device has an assigned relay index
            # relay_mgr.set() drives the GPIO pin and syncs I2C
            relay_mgr.set(idx, state)
