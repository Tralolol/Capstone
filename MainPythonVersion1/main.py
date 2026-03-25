#!/usr/bin/env python3
"""
main.py — Boot + Control Loop Orchestrator
============================================
PURPOSE:
    This is the entry point. Run this file to start the system:
        python main.py

    It initializes all subsystems, then runs the control loop:
        SENSE → LOG → DECIDE → ACTUATE → REFRESH HMI → SLEEP → repeat

    The loop is non-blocking — it uses Tkinter's root.after() scheduler
    so the GUI stays responsive between loop cycles.

BOOT SEQUENCE:
    1. Check PI_AVAILABLE (from hardware.py) to determine LIVE vs SIMULATION mode
    2. Create SensorManager  (sensors.py)   — polls SHT31D + float switch
    3. Create RelayManager   (relays.py)    — 8 GPIO relays + I2C expansion, all OFF
    4. Create LightManager   (lights.py)    — PCA9685 PWM for LED strips, all OFF
    5. Create Database        (database.py)  — open/create sensor_data.db
    6. Create Tkinter root + HMI (hmi.py)   — build the GUI
    7. Start the control loop               — first cycle runs immediately

CONTROL LOOP (runs every LOOP_INTERVAL_MS milliseconds):
    SENSE:    sensor_mgr.read()                → get temp, humidity, float switch
    LOG:      db.log(temp, humidity)            → write to SQLite
    DECIDE:   decide(temp, humidity)            → compare vs targets → relay commands
    ACTUATE:  apply_decisions(relay_mgr, ...)   → set relays 0–3 based on commands
    HMI:      hmi.refresh(temp, humidity, mode) → update screen display
    SLEEP:    root.after(LOOP_INTERVAL_MS, ...) → wait, then repeat

DEPENDENCIES:
    Imports all other project modules. This is the only file you run directly.
"""

import tkinter as tk

# ── PROJECT MODULE IMPORTS ──
# Each module handles one responsibility. See their docstrings for details.
from hardware import PI_AVAILABLE         # True if running on Pi, False on PC
from sensors import SensorManager         # Polls SHT31D temp/humidity + float switch
from relays import RelayManager           # Controls 8 GPIO relays + I2C expansion
from lights import LightManager           # Controls PCA9685 PWM for LED strips
from database import Database             # SQLite logging (sensor_data.db)
from controller import decide, apply_decisions  # Compare actual vs target → relay commands
from hmi import HMI                       # Tkinter GUI (main screen + popups)


# ╔═══════════════════════════════════════════════════════════════════════╗
# ║  >>> CHANGE THIS: CONTROL LOOP TIMING <<<                           ║
# ╠═══════════════════════════════════════════════════════════════════════╣
# ║  How often the Sense→Log→Decide→Actuate→HMI cycle runs.            ║
# ║  Value is in MILLISECONDS (1000ms = 1 second).                      ║
# ║                                                                     ║
# ║  5000 = every 5 seconds (good default for environmental control)    ║
# ║  2000 = every 2 seconds (faster response, more DB writes)           ║
# ║  10000 = every 10 seconds (slower, lighter on resources)            ║
# ╚═══════════════════════════════════════════════════════════════════════╝
LOOP_INTERVAL_MS = 5000  # <<< CHANGE — milliseconds between loop cycles


def main():
    """
    Main entry point. Initializes everything and starts the loop.
    """

    # ── DETERMINE MODE ──
    # PI_AVAILABLE is set in hardware.py at import time.
    # If True, all hardware is real. If False, all hardware is mocked.
    mode = "LIVE" if PI_AVAILABLE else "SIMULATION"
    print(f"[BOOT] LED Shelf Controller — {mode} mode")

    # ═══════════════════════════════════════════════════════════════
    # INIT SUBSYSTEMS — order matters (HMI depends on relay_mgr + light_mgr)
    # ═══════════════════════════════════════════════════════════════

    # 1. SENSORS — creates the SHT31D sensor object (or mock)
    #    After this, sensor_mgr.read() is ready to call.
    sensor_mgr = SensorManager()

    # 2. RELAYS — creates 8 GPIO relay objects + I2C expansion bus
    #    All relays start in SAFE state (OFF) automatically.
    relay_mgr = RelayManager()

    # 3. LIGHTS — creates PCA9685 PWM driver (or mock)
    #    All LED channels start at 0% brightness.
    light_mgr = LightManager()

    # 4. DATABASE — opens (or creates) sensor_data.db
    #    The readings table is created if it doesn't exist.
    #    ╔═══════════════════════════════════════════════════════════╗
    #    ║  >>> CHANGE THIS: DATABASE FILE PATH <<<                 ║
    #    ║  Default is "sensor_data.db" in the current directory.   ║
    #    ║  Pass a full path for a different location, e.g.:        ║
    #    ║  db = Database("/home/pi/data/sensor_data.db")           ║
    #    ╚═══════════════════════════════════════════════════════════╝
    db = Database()  # <<< CHANGE path here if needed

    # 5. HMI — creates the Tkinter window and all UI elements.
    #    Receives relay_mgr and light_mgr so buttons/sliders can
    #    control hardware directly.
    root = tk.Tk()
    hmi = HMI(root, relay_mgr, light_mgr)

    # ═══════════════════════════════════════════════════════════════
    # CONTROL LOOP — runs every LOOP_INTERVAL_MS milliseconds
    # Uses root.after() for non-blocking scheduling (keeps GUI alive)
    # ═══════════════════════════════════════════════════════════════
    def loop():
        """
        One cycle of the control loop.
        Called immediately on boot, then every LOOP_INTERVAL_MS after that.
        """

        # ── SENSE ──
        # Poll all sensors. Returns (temp_C, humidity_%, float_switch_bool).
        # On Pi: reads real I2C data from SHT31D.
        # On PC: MockSensor returns random realistic values.
        temp, hum, flt = sensor_mgr.read()  # ← RECEIVES FROM sensors.py
        print(f"[SENSE] T={temp}\u00b0C  H={hum}%  Float={flt}")

        # ── LOG ──
        # Write the reading to SQLite with a timestamp.
        # This builds up a history in sensor_data.db for later analysis.
        db.log(temp, hum)  # ← SENDS TO database.py

        # ── DECIDE ──
        # Compare actual readings vs target setpoints (defined in controller.py).
        # Returns a dict like {"fan": True, "heater": False, "exhaust": True, ...}
        actions = decide(temp, hum)  # ← RECEIVES FROM controller.py
        print(f"[DECIDE] {actions}")

        # ── ACTUATE ──
        # Push the decide() output to the relay hardware.
        # Only touches auto-controlled relays (0–3). Manual relays (4–7) untouched.
        apply_decisions(relay_mgr, actions)  # ← SENDS TO relays.py

        # ── REFRESH HMI ──
        # Update the temperature, humidity, and mode labels on the main screen.
        hmi.refresh(temp, hum, mode=mode)  # ← SENDS TO hmi.py

        # ── SLEEP → REPEAT ──
        # Schedule the next loop cycle. root.after() is non-blocking —
        # the Tkinter GUI continues responding to clicks/sliders while waiting.
        root.after(LOOP_INTERVAL_MS, loop)

    # ── KICK OFF ──
    # Run the first loop cycle immediately (don't wait LOOP_INTERVAL_MS).
    loop()

    # ── START TKINTER MAINLOOP ──
    # This blocks here until the user closes the window.
    # All loop cycles and GUI events happen inside mainloop.
    root.mainloop()

    # ── SHUTDOWN ──
    # After the window closes, clean up the database connection.
    db.close()
    print("[EXIT] Shutdown complete.")


# ═══════════════════════════════════════════════════════════════════════
# ENTRY POINT — run this file directly: python main.py
# ═══════════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    main()
