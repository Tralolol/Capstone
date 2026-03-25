"""
hardware.py — Hardware Abstraction Layer (HAL)
===============================================
PURPOSE:
    This is the ONLY file that talks directly to Pi hardware libraries.
    Every other module (sensors.py, relays.py, lights.py, etc.) imports
    from HERE — never directly from gpiozero, smbus, board, etc.

HOW THE FALLBACK WORKS:
    On import, we try to load all Pi-specific libraries (board, smbus,
    adafruit_sht31d, adafruit_pca9685, gpiozero). If ANY of them fail
    (because we're on a Windows/Mac/Linux PC without Pi hardware),
    we set PI_AVAILABLE = False and all the get_*() factory functions
    return Mock objects that behave identically but do nothing physical.

    This means: the exact same code runs on your PC and on the Pi.
    Zero changes needed when moving between them.

MOCK CLASSES:
    MockGPIO      — stands in for gpiozero.LED  (relay outputs, status LED)
    MockI2CBus    — stands in for smbus.SMBus    (I2C relay expansion board)
    MockSensor    — stands in for SHT31D         (temp/humidity sensor)
    MockPWMChannel— stands in for one PCA9685 channel
    MockPCA9685   — stands in for the 16-ch PWM driver (LED dimming)

FACTORY FUNCTIONS (what other modules call):
    get_gpio(pin)       → returns real GPIO or MockGPIO
    get_i2c_bus(bus)    → returns real SMBus or MockI2CBus
    get_sensor_sht31()  → returns real SHT31D or MockSensor
    get_pwm_driver()    → returns real PCA9685 or MockPCA9685
"""

import random  # Used by MockSensor to generate fake but realistic readings


# ╔═══════════════════════════════════════════════════════════════════════╗
# ║  HARDWARE DETECTION — THIS SETS PI_AVAILABLE FOR THE WHOLE PROJECT  ║
# ╠═══════════════════════════════════════════════════════════════════════╣
# ║  If ALL Pi libraries import successfully → PI_AVAILABLE = True      ║
# ║  If ANY fail (ImportError / NotImplementedError) → False            ║
# ║  Every module checks this flag to decide real vs mock behavior.     ║
# ╚═══════════════════════════════════════════════════════════════════════╝
try:
    import board            # Adafruit Blinka — provides board.SCL, board.SDA, board.I2C()
    import busio            # Adafruit Blinka — provides busio.I2C for PCA9685
    from smbus import SMBus # Python SMBus — low-level I2C read/write for relay expansion
    import adafruit_sht31d  # Adafruit driver for SHT31-D temp/humidity sensor
    import adafruit_pca9685 # Adafruit driver for PCA9685 16-channel PWM
    from gpiozero import LED as _GPIOLED  # gpiozero GPIO output (used for relays + status LED)
    PI_AVAILABLE = True
except (ImportError, NotImplementedError):
    PI_AVAILABLE = False


# ═══════════════════════════════════════════════════════════════════════
# MOCK CLASSES — Used when Pi libraries are not installed (PC testing)
# ═══════════════════════════════════════════════════════════════════════


class MockGPIO:
    """
    Simulates a single GPIO output pin (used for relays and the status LED).
    Mirrors the gpiozero.LED interface: .on(), .off(), and tracks .state.
    On a real Pi, gpiozero.LED drives the physical pin HIGH or LOW.
    Here we just flip a boolean so the rest of the code works unchanged.
    """
    def __init__(self, pin):
        self.pin = pin      # Store the pin number for debug/logging reference
        self.state = False   # False = OFF, True = ON (mirrors relay/LED physical state)

    def on(self):
        """Set this output HIGH (relay energized / LED lit)."""
        self.state = True

    def off(self):
        """Set this output LOW (relay de-energized / LED dark)."""
        self.state = False


class MockI2CBus:
    """
    Simulates the SMBus I2C bus used to communicate with the relay expansion
    board (MCP23008 or similar at address 0x20). On the real Pi, write_byte_data()
    sends a byte over I2C to set relay states. Here it's a no-op.
    """
    def write_byte_data(self, addr, reg, val):
        """
        Would write 'val' to register 'reg' at I2C address 'addr'.
        Example: write_byte_data(0x20, 0x0A, 0xFF) = all 8 expansion relays ON.
        In mock mode, does nothing.
        """
        pass

    def read_byte_data(self, addr, reg):
        """
        Would read a byte from register 'reg' at I2C address 'addr'.
        In mock mode, always returns 0.
        """
        return 0


class MockSensor:
    """
    Simulates the SHT31-D temperature and humidity sensor.
    Returns randomized but realistic indoor values so the control loop
    and HMI have data to display and the decide logic can trigger relays.

    Real SHT31D communicates over I2C (default address 0x44).
    It also has a built-in heater to clear condensation — we simulate
    the heater property but it doesn't do anything in mock mode.
    """
    def __init__(self):
        self._heater = False  # Tracks heater on/off state

    @property
    def temperature(self):
        """Return a simulated temperature in °C (range roughly 19–28)."""
        return round(22.0 + random.uniform(-3, 6), 1)

    @property
    def relative_humidity(self):
        """Return a simulated humidity in % (range roughly 40–75)."""
        return round(55.0 + random.uniform(-15, 20), 1)

    @property
    def heater(self):
        """Read heater state. Real sensor returns True/False."""
        return self._heater

    @heater.setter
    def heater(self, val):
        """Set heater on/off. Real sensor heats the element to clear moisture."""
        self._heater = val


class MockPWMChannel:
    """
    Simulates a single channel of the PCA9685 16-channel PWM driver.
    The real PCA9685 outputs a PWM signal (0–100% duty cycle) to control
    LED brightness. duty_cycle is a 16-bit value: 0 = fully off, 0xFFFF = fully on.
    """
    def __init__(self, idx):
        self.idx = idx      # Channel index (0–15)
        self._duty = 0      # Current duty cycle (0 to 65535)

    @property
    def duty_cycle(self):
        """Read current duty cycle (0–65535)."""
        return self._duty

    @duty_cycle.setter
    def duty_cycle(self, val):
        """Set duty cycle, clamped to valid 16-bit range."""
        self._duty = max(0, min(0xFFFF, int(val)))


class MockPCA9685:
    """
    Simulates the full PCA9685 16-channel PWM driver board.
    Connected via I2C (default address 0x40). Frequency is typically 60Hz for LEDs.
    Each of the 16 channels independently controls one LED color strip.
    """
    def __init__(self):
        self.frequency = 60  # PWM frequency in Hz (60 is standard for LED dimming)
        self.channels = [MockPWMChannel(i) for i in range(16)]  # 16 independent channels


# ╔═══════════════════════════════════════════════════════════════════════╗
# ║  FACTORY FUNCTIONS — ALL OTHER MODULES USE THESE TO GET HARDWARE    ║
# ╠═══════════════════════════════════════════════════════════════════════╣
# ║  These check PI_AVAILABLE and return the right real/mock object.    ║
# ║  This is the ONLY place where the real↔mock decision is made.      ║
# ╚═══════════════════════════════════════════════════════════════════════╝


def get_gpio(pin):
    """
    Return a GPIO output object for the given BCM pin number.

    On Pi: returns gpiozero.LED(pin) — drives the physical GPIO pin.
    On PC: returns MockGPIO(pin) — tracks state in memory only.

    Used by: relays.py (8 relay outputs + status LED), sensors.py (float switch)
    """
    if PI_AVAILABLE:
        return _GPIOLED(pin)
    return MockGPIO(pin)


def get_i2c_bus(bus_num=1):
    """
    Return an SMBus I2C bus object.

    On Pi: returns SMBus(1) — the default I2C bus on Raspberry Pi (GPIO 2=SDA, 3=SCL).
    On PC: returns MockI2CBus() — silently absorbs all write/read calls.

    Used by: relays.py (to communicate with the I2C relay expansion board at 0x20)
    """
    if PI_AVAILABLE:
        return SMBus(bus_num)
    return MockI2CBus()


def get_sensor_sht31():
    """
    Return an SHT31-D temperature/humidity sensor object.

    On Pi: initializes real I2C bus via board.I2C() and creates adafruit_sht31d.SHT31D.
           The sensor sits on I2C address 0x44 by default.
    On PC: returns MockSensor() with randomized realistic readings.

    Used by: sensors.py (SensorManager polls this every loop cycle)
    """
    if PI_AVAILABLE:
        i2c = board.I2C()  # Uses board.SCL (GPIO 3) and board.SDA (GPIO 2)
        return adafruit_sht31d.SHT31D(i2c)
    return MockSensor()


def get_pwm_driver():
    """
    Return a PCA9685 16-channel PWM driver object.

    On Pi: initializes I2C via busio and creates adafruit_pca9685.PCA9685.
           Default I2C address is 0x40. Frequency set to 60Hz for LED dimming.
    On PC: returns MockPCA9685() — 16 mock channels that track duty cycle values.

    Used by: lights.py (LightManager controls LED brightness per shelf/color)
    """
    if PI_AVAILABLE:
        i2c = busio.I2C(board.SCL, board.SDA)  # SCL = GPIO 3, SDA = GPIO 2
        pwm = adafruit_pca9685.PCA9685(i2c)
        pwm.frequency = 60  # 60Hz PWM frequency — standard for LED strips
        return pwm
    return MockPCA9685()
