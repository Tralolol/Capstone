"""
relays.py — Relay Control Module
==================================
PURPOSE:
    Controls 8 GPIO-driven relays on the Pi's header pins, PLUS an I2C
    relay expansion board (e.g., MCP23008) at address 0x20 with 8 more
    relays. Also drives a status LED that lights when ANY relay is on.

HARDWARE LAYOUT:
    - 8 "on-board" relays: each wired to a specific BCM GPIO pin on the Pi.
      These are driven using gpiozero.LED — HIGH = relay energized = ON.
    - I2C expansion relays: controlled by writing a single byte to the
      MCP23008 output register (0x0A). Each bit = one relay (bit 0 = relay 1,
      bit 7 = relay 8). 1 = ON, 0 = OFF.
    - Status LED on GPIO 12: lights up whenever at least one relay is active.

DATA FLOW:
    - controller.py calls relay_mgr.set(idx, True/False) for auto-controlled relays (0–3)
    - hmi.py calls relay_mgr.toggle(idx) when user clicks a relay button
    - hmi.py calls relay_mgr.set_all(True/False) for Master ON/OFF and All ON/OFF
    - Every state change triggers _sync_i2c() to push the full state byte to I2C

DEPENDENCIES:
    Imports from hardware.py ONLY (get_gpio, get_i2c_bus).
"""

from hardware import get_gpio, get_i2c_bus


# ╔═══════════════════════════════════════════════════════════════════════╗
# ║  >>> CHANGE THESE: I2C RELAY EXPANSION BOARD SETTINGS <<<           ║
# ╠═══════════════════════════════════════════════════════════════════════╣
# ║  I2C_ADDR  — I2C address of the relay expansion board.             ║
# ║              Default 0x20 for MCP23008 with A0/A1/A2 all grounded. ║
# ║              If you jumper address pins, this changes.              ║
# ║  IOCONF    — IO configuration register. 0x00 = all pins as output. ║
# ║  OUTREG    — Output register. Writing here sets relay states.      ║
# ╚═══════════════════════════════════════════════════════════════════════╝
I2C_ADDR = 0x20   # <<< CHANGE if your expansion board has a different address
IOCONF   = 0x00   # IO direction register (0x00 = all 8 pins are outputs)
OUTREG   = 0x0A   # Output latch register (write relay states here)


# ╔═══════════════════════════════════════════════════════════════════════╗
# ║  >>> CHANGE THESE: GPIO PIN ASSIGNMENTS FOR ON-BOARD RELAYS <<<     ║
# ╠═══════════════════════════════════════════════════════════════════════╣
# ║  RELAY_PINS — list of 8 BCM GPIO pin numbers, one per relay.       ║
# ║  Order matters: index 0 = relay 1, index 7 = relay 8.              ║
# ║  These must match the physical wiring on your relay board/hat.     ║
# ║                                                                     ║
# ║  STATUS_LED_PIN — BCM pin for the indicator LED on the relay board. ║
# ║  Lights up when ANY relay is active. Set to your board's LED pin.   ║
# ╚═══════════════════════════════════════════════════════════════════════╝
RELAY_PINS = [5, 6, 13, 16, 19, 20, 21, 26]  # <<< CHANGE to match your wiring
STATUS_LED_PIN = 12                            # <<< CHANGE to match your board


class RelayManager:
    """
    Manages all 8 relays + I2C expansion + status LED.

    Public interface:
        .states     — list of 8 booleans, current on/off state per relay
        .toggle(i)  — flip relay i
        .set(i, b)  — set relay i to True (ON) or False (OFF)
        .set_all(b) — set ALL 8 relays at once

    The HMI reads .states[] to update button colors.
    The controller calls .set() to actuate auto-controlled relays.
    """

    NUM_RELAYS = 8  # Total number of GPIO relays we're managing

    def __init__(self):
        # ── INIT I2C EXPANSION ──
        # Get the I2C bus (real SMBus on Pi, MockI2CBus on PC)
        self.i2cbus = get_i2c_bus()
        # Configure all 8 pins on the expansion chip as OUTPUTS
        # by writing 0x00 to the IOCONF register (0 = output, 1 = input)
        self.i2cbus.write_byte_data(I2C_ADDR, IOCONF, 0x00)

        # ── INIT GPIO RELAYS ──
        # Status LED — turns on when any relay is active
        self.status_led = get_gpio(STATUS_LED_PIN)
        # Create 8 GPIO output objects, one per relay pin
        # On Pi: these are real gpiozero.LED objects driving physical pins
        # On PC: these are MockGPIO objects tracking state in memory
        self.relays = [get_gpio(pin) for pin in RELAY_PINS]

        # ── STATE TRACKING ──
        # List of 8 booleans — True = ON, False = OFF
        # This is the single source of truth. The HMI reads this,
        # and _sync_i2c() converts it to the byte sent over I2C.
        self.states = [False] * self.NUM_RELAYS

        # ── SAFE STATE ON BOOT ──
        # Turn everything OFF on startup (relays default safe)
        self.set_all(False)

    def toggle(self, idx):
        """
        Flip a single relay: if it's ON, turn it OFF; if OFF, turn ON.
        Called by HMI when user clicks an individual relay button.

        Args:
            idx: relay index 0–7
        """
        self.set(idx, not self.states[idx])

    def set(self, idx, state: bool):
        """
        Set a specific relay to ON (True) or OFF (False).

        Called by:
            - controller.py → apply_decisions() for auto relays (0–3)
            - HMI relay popup → individual button clicks

        Args:
            idx:   relay index 0–7
            state: True = energize relay (ON), False = de-energize (OFF)

        After setting the GPIO pin, also syncs the full state to the I2C
        expansion board and updates the status LED.
        """
        if 0 <= idx < self.NUM_RELAYS:
            self.states[idx] = state
            # Drive the physical GPIO pin (or mock) HIGH/LOW
            self.relays[idx].on() if state else self.relays[idx].off()
            # Push updated state byte to I2C expansion + status LED
            self._sync_i2c()

    def set_all(self, state: bool):
        """
        Set ALL 8 relays to the same state at once.

        Called by:
            - HMI Master ON/OFF button → toggle_master()
            - HMI relay popup → "All ON" / "All OFF" buttons
            - __init__() → safe state on boot (all OFF)

        Args:
            state: True = all ON, False = all OFF
        """
        for i in range(self.NUM_RELAYS):
            self.states[i] = state
            self.relays[i].on() if state else self.relays[i].off()
        # Single I2C write after setting all pins (more efficient than 8 writes)
        self._sync_i2c()

    def _sync_i2c(self):
        """
        Write the current relay state to the I2C expansion board and
        update the status LED.

        How the byte works:
            Each bit in the byte corresponds to one relay on the expansion.
            Bit 0 = relay 1, bit 1 = relay 2, ..., bit 7 = relay 8.
            Example: states = [True, False, True, False, False, False, False, False]
                     byte = 0b00000101 = 0x05 → relays 1 and 3 ON, rest OFF.

        The status LED is ON if ANY relay in the states list is True.
        """
        # Build the byte: set bit i if relay i is ON
        byte_val = sum(1 << i for i, s in enumerate(self.states) if s)
        # Write the byte to the output register on the I2C expansion chip
        self.i2cbus.write_byte_data(I2C_ADDR, OUTREG, byte_val)
        # Status LED: ON if any relay is active, OFF if all are off
        self.status_led.on() if any(self.states) else self.status_led.off()
