"""
lights.py — PWM LED Control Module
=====================================
PURPOSE:
    Drives LED strip brightness via the PCA9685 16-channel PWM board.
    Each shelf has 4 color channels: Red, Green, Blue, Purple.
    3 shelves × 4 colors = 12 channels used, 4 spare.

HARDWARE:
    PCA9685 board connected over I2C (default address 0x40, set in hardware.py).
    Each channel outputs a PWM signal at 60Hz. The duty cycle controls brightness:
        0x0000 (0)     = fully OFF  (0%)
        0xFFFF (65535) = fully ON   (100%)
    The PWM output connects to a MOSFET or LED driver that dims the strip.

DATA FLOW:
    - hmi.py shelf popup sliders → call light_mgr.set_color(shelf, color, percent)
    - main.py could also call set_shelf() or all_off() programmatically
    - get_levels() is available for HMI to read back current values

DEPENDENCIES:
    Imports from hardware.py ONLY (get_pwm_driver).
"""

from hardware import get_pwm_driver


# ╔═══════════════════════════════════════════════════════════════════════╗
# ║  >>> CHANGE THIS: PWM CHANNEL MAPPING PER SHELF <<<                 ║
# ╠═══════════════════════════════════════════════════════════════════════╣
# ║  Maps each shelf's color to a PCA9685 channel number (0–15).        ║
# ║  Adjust these to match how your LED strips are physically wired    ║
# ║  to the PCA9685 breakout board.                                     ║
# ║                                                                     ║
# ║  Shelf 1: channels 0–3    (Red=0, Green=1, Blue=2, Purple=3)       ║
# ║  Shelf 2: channels 4–7    (Red=4, Green=5, Blue=6, Purple=7)       ║
# ║  Shelf 3: channels 8–11   (Red=8, Green=9, Blue=10, Purple=11)     ║
# ║  Spare:   channels 12–15  (available for future use)                ║
# ║                                                                     ║
# ║  To add a 4th shelf, add:  4: {"red": 12, "green": 13, ...}       ║
# ╚═══════════════════════════════════════════════════════════════════════╝
SHELF_CHANNELS = {
    1: {"red": 0,  "green": 1,  "blue": 2,  "purple": 3},    # <<< CHANGE channel numbers
    2: {"red": 4,  "green": 5,  "blue": 6,  "purple": 7},    # <<< CHANGE channel numbers
    3: {"red": 8,  "green": 9,  "blue": 10, "purple": 11},   # <<< CHANGE channel numbers
    # channels 12–15 are spare — add shelf 4 here if needed
}


class LightManager:
    """
    Controls LED brightness for all shelves via PCA9685 PWM.

    Public interface:
        .set_color(shelf_id, color, percent)  — set one color on one shelf (0–100%)
        .set_shelf(shelf_id, r, g, b, p)      — set all 4 colors at once
        .all_off()                             — turn off every LED channel
        .get_levels(shelf_id)                  — read back current % per color
        .levels                                — dict of all current levels
    """

    def __init__(self):
        # Get the PCA9685 driver (real on Pi, MockPCA9685 on PC)
        # On Pi: this initializes I2C and talks to the physical PCA9685 at 0x40
        # On PC: MockPCA9685 just tracks duty cycle values in memory
        self.pwm = get_pwm_driver()

        # ── LEVEL TRACKING ──
        # Stores current intensity (0–100) per shelf per color.
        # Used by HMI to read back values and by get_levels().
        # Structure: { shelf_id: { "red": 0, "green": 0, "blue": 0, "purple": 0 } }
        self.levels = {}
        for shelf_id in SHELF_CHANNELS:
            self.levels[shelf_id] = {color: 0 for color in SHELF_CHANNELS[shelf_id]}

    def set_color(self, shelf_id, color, percent):
        """
        Set one color channel on one shelf to a brightness percentage.

        This is the main function called by the HMI sliders. When the user
        drags the "Red Light" slider on Shelf 2 to 75%, this gets called as:
            light_mgr.set_color(2, "red", 75)

        The percent (0–100) is converted to a 16-bit duty cycle (0–65535)
        and written to the appropriate PCA9685 channel.

        Args:
            shelf_id: which shelf (1, 2, or 3) — must be a key in SHELF_CHANNELS
            color:    which color ("red", "green", "blue", "purple")
            percent:  brightness level 0–100
        """
        # Validate shelf and color exist in our mapping
        if shelf_id not in SHELF_CHANNELS or color not in SHELF_CHANNELS[shelf_id]:
            return

        # Clamp to 0–100
        percent = max(0, min(100, int(percent)))

        # Look up which PCA9685 channel this shelf+color maps to
        ch_idx = SHELF_CHANNELS[shelf_id][color]

        # Convert 0–100% to 0–65535 (16-bit PWM duty cycle)
        # 0%   → 0x0000 = completely off
        # 50%  → 0x7FFF = half brightness
        # 100% → 0xFFFF = fully on
        raw = int((percent / 100) * 0xFFFF)

        # Write the duty cycle to the PCA9685 channel
        # On Pi: this changes the physical PWM output immediately
        # On PC: MockPWMChannel just stores the value
        self.pwm.channels[ch_idx].duty_cycle = raw

        # Update our internal tracking dict
        self.levels[shelf_id][color] = percent

    def set_shelf(self, shelf_id, r=0, g=0, b=0, p=0):
        """
        Set all 4 color channels on a shelf at once.
        Convenience wrapper — calls set_color() for each.

        Args:
            shelf_id: which shelf (1, 2, or 3)
            r: red brightness 0–100
            g: green brightness 0–100
            b: blue brightness 0–100
            p: purple brightness 0–100
        """
        self.set_color(shelf_id, "red", r)
        self.set_color(shelf_id, "green", g)
        self.set_color(shelf_id, "blue", b)
        self.set_color(shelf_id, "purple", p)

    def all_off(self):
        """
        Turn OFF every LED channel on every shelf.
        Called on shutdown or emergency stop.
        """
        for shelf_id in SHELF_CHANNELS:
            self.set_shelf(shelf_id, 0, 0, 0, 0)

    def get_levels(self, shelf_id):
        """
        Return the current brightness levels for a shelf.

        Returns:
            dict: {"red": 0–100, "green": 0–100, "blue": 0–100, "purple": 0–100}
            Empty dict if shelf_id not found.

        Used by HMI to initialize slider positions if re-opening a popup.
        """
        return self.levels.get(shelf_id, {})
