"""
sensors.py — Sensor Polling Module
====================================
PURPOSE:
    Reads all environmental sensors each control loop cycle.
    Currently handles:
      1. SHT31-D  — temperature (°C) and relative humidity (%)
      2. Float switch — water level detection (True = triggered)

    The SHT31-D has a built-in heater element to burn off condensation.
    We run it briefly every HEATER_INTERVAL reads to keep readings accurate.

DATA FLOW:
    main.py calls  sensor_mgr.read()  every loop cycle.
    read() returns a tuple: (temperature, humidity, float_switch)
    main.py then passes temp/humidity to:
      - database.py  → log to SQLite
      - controller.py → decide what relays to turn on/off
      - hmi.py        → display on screen

DEPENDENCIES:
    Imports from hardware.py ONLY — never directly from board/adafruit libs.
    hardware.py handles the real-vs-mock decision automatically.
"""

from hardware import get_sensor_sht31, get_gpio, PI_AVAILABLE
import time


class SensorManager:
    """
    Manages all sensor hardware. Call .read() to poll everything at once.

    Attributes after calling .read():
        self.temperature  — last temp reading in °C  (float)
        self.humidity     — last humidity reading in % (float)
        self.float_switch — True if float switch is triggered (water level high)
    """

    # ╔═══════════════════════════════════════════════════════════════╗
    # ║  >>> CHANGE THIS: HEATER INTERVAL <<<                       ║
    # ║  How many sensor reads between running the SHT31D heater.   ║
    # ║  At 5-sec loop interval, 10 = heater runs every 50 seconds. ║
    # ╚═══════════════════════════════════════════════════════════════╝
    HEATER_INTERVAL = 10

    def __init__(self):
        # Get the SHT31-D sensor (real on Pi, MockSensor on PC)
        # Real sensor communicates over I2C at address 0x44
        self.sensor = get_sensor_sht31()

        # ╔═══════════════════════════════════════════════════════════╗
        # ║  >>> CHANGE THIS: FLOAT SWITCH GPIO PIN <<<              ║
        # ║  BCM pin number where your float switch is wired.       ║
        # ║  Float switch = normally open, closes when water rises.  ║
        # ║  Wire between this GPIO pin and GND (uses internal       ║
        # ║  pull-up on the Pi).                                     ║
        # ╚═══════════════════════════════════════════════════════════╝
        FLOAT_SWITCH_PIN = 24  # <<< CHANGE THIS to match your wiring

        # On Pi: create a real GPIO input for the float switch
        # On PC: set to None (mock always returns False)
        self._float_gpio = get_gpio(FLOAT_SWITCH_PIN) if PI_AVAILABLE else None

        # Internal counter — tracks how many reads since last heater cycle
        self._read_count = 0

        # Last-read values (accessible as attributes after calling .read())
        self.temperature = 0.0
        self.humidity = 0.0
        self.float_switch = False

    def read(self):
        """
        Poll ALL sensors and return current readings.

        Returns:
            tuple: (temperature_C, humidity_percent, float_switch_bool)

        This is called once per control loop cycle by main.py.
        The returned values get passed to database, controller, and HMI.
        """

        # ── READ SHT31-D (temperature + humidity) ──
        # On Pi: reads real I2C data from the physical sensor
        # On PC: MockSensor returns random realistic values
        self.temperature = self.sensor.temperature
        self.humidity = self.sensor.relative_humidity

        # ── READ FLOAT SWITCH ──
        # On Pi: check if the GPIO input is pulled LOW (switch closed = water high)
        # gpiozero Button/LED objects have .is_pressed — check if it exists
        # On PC: _float_gpio is None, so we default to False
        if self._float_gpio and hasattr(self._float_gpio, 'is_pressed'):
            self.float_switch = self._float_gpio.is_pressed
        else:
            self.float_switch = False

        # ── HEATER MAINTENANCE ──
        # SHT31D can accumulate moisture on the sensing element over time,
        # causing drift. The built-in heater burns it off in ~1 second.
        # We only run it periodically (every HEATER_INTERVAL reads).
        self._read_count += 1
        if self._read_count >= self.HEATER_INTERVAL:
            self._read_count = 0
            self._run_heater()

        return self.temperature, self.humidity, self.float_switch

    def _run_heater(self):
        """
        Activate the SHT31D's internal heater for 1 second to clear condensation.
        This is called automatically by read() every HEATER_INTERVAL cycles.
        On PC mock, the heater property is tracked but does nothing physical.
        """
        self.sensor.heater = True   # Turn heater ON
        time.sleep(1)               # Wait 1 second for it to burn off moisture
        self.sensor.heater = False  # Turn heater OFF
