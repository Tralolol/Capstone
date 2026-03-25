"""
hmi.py — Tkinter HMI (Human-Machine Interface)
=================================================
PURPOSE:
    The touchscreen GUI that runs on the Pi's display (or a PC monitor).
    Faithfully recreates the original MOC designs from IssacsGenius.py and HMI.py:

    MAIN SCREEN:
        - Digital clock (top left, updates every second)
        - Master ON/OFF button (toggles all 8 relays at once)
        - Sensor readout panel (temp, humidity, mode indicator)
        - 3 shelf buttons → each opens a shelf LED popup
        - "Open Relay Controls" button → opens the relay popup
        - Status bar (last update time)
        - Fullscreen by default, ESC to exit fullscreen

    RELAY POPUP (matches HMIRelayTest.py MOC):
        - Title: "Relay Control Panel"
        - "All ON" / "All OFF" buttons
        - 8 individual relay toggle buttons in a 4-row × 2-column grid
        - Each button shows "Relay N: ON/OFF" and is green (ON) or red (OFF)

    SHELF POPUP (matches IssacsGenius.py / HMI.py MOC):
        - Title: "Shelf N LEDs Intensity"
        - 4 color sliders: Red, Green, Blue, Purple
        - Each slider goes 0–100% and shows current percentage
        - Slider trough is colored to match the LED color
        - Moving a slider immediately calls light_mgr.set_color()

DATA FLOW:
    - RECEIVES: temp + humidity from main.py via hmi.refresh()
    - SENDS TO relays.py: relay_mgr.toggle(), .set_all() on button clicks
    - SENDS TO lights.py: light_mgr.set_color() on slider changes
    - READS FROM relays.py: relay_mgr.states[] to sync button colors

DEPENDENCIES:
    tkinter (Python standard library — included with Python on Pi and most PCs).
    Does NOT import from hardware.py — talks to hardware through relay_mgr and light_mgr.
"""

import tkinter as tk
from time import strftime
from datetime import datetime


class HMI:
    """
    Main HMI class. Creates the Tkinter window and all UI elements.

    Constructor args:
        root:      tk.Tk() instance (created in main.py)
        relay_mgr: RelayManager instance (from relays.py)
        light_mgr: LightManager instance (from lights.py)

    Public interface:
        .refresh(temp, humidity, mode)  — called each loop cycle by main.py
                                          to update the sensor display
    """

    def __init__(self, root, relay_mgr, light_mgr):
        # ── STORE REFERENCES TO HARDWARE MANAGERS ──
        # These are the relay and light managers from relays.py and lights.py.
        # The HMI calls their methods when the user interacts with buttons/sliders.
        self.root = root
        self.relay_mgr = relay_mgr   # ← relays.py RelayManager (toggle/set/set_all)
        self.light_mgr = light_mgr   # ← lights.py LightManager (set_color)

        # ── WINDOW SETUP ──
        self.root.title("LED Shelf Controller")
        self.root.configure(bg="white")
        # Start fullscreen (for Pi touchscreen). ESC key exits fullscreen.
        self.root.attributes("-fullscreen", True)
        self.root.bind("<Escape>", lambda e: self.root.attributes("-fullscreen", False))

        # ── RELAY POPUP BUTTON REFERENCES ──
        # When the relay popup is open, this list holds references to the 8
        # relay toggle buttons so we can update their text/color when state changes.
        # Empty when popup is closed.
        self._relay_buttons = []

        # Build all UI elements and start the clock
        self._build_ui()
        self._tick_clock()

    # ═══════════════════════════════════════════════════════════════
    # BUILD THE MAIN SCREEN
    # ═══════════════════════════════════════════════════════════════
    def _build_ui(self):
        """
        Constructs the entire main screen layout:
            Clock → Master button → Title → Sensor panel →
            Shelf buttons → Relay button → Status bar
        """

        # ── CLOCK (top left) ──
        # Shows current time in HH:MM:SS AM/PM format.
        # Updates every 1000ms via _tick_clock().
        self.clock_lbl = tk.Label(
            self.root, font=("Calibri", 25, "bold"), fg="black", bg="white"
        )
        self.clock_lbl.pack(anchor="w", padx=10, pady=(10, 0))

        # ── MASTER ON/OFF BUTTON ──
        # Toggles ALL 8 relays at once via relay_mgr.set_all().
        # Green when ON, red when OFF. Matches the MOC from IssacsGenius.py.
        self._master_on = True  # Tracks master toggle state
        self.master_btn = tk.Button(
            self.root, text="Master ON", bg="green", fg="black",
            font=("Calibri", 10, "bold"), width=12, height=2,
            command=self._toggle_master  # ← calls relay_mgr.set_all()
        )
        self.master_btn.pack(pady=10)

        # ── MAIN PANEL (center content) ──
        main_frame = tk.Frame(self.root, bg="white")
        main_frame.pack(expand=True)

        # Title
        tk.Label(
            main_frame, text="LED Shelf Control Panel",
            font=("Arial", 16, "bold"), bg="white"
        ).pack(pady=10)

        # ── SENSOR READOUT PANEL ──
        # Displays temperature, humidity, and current mode (LIVE or SIMULATION).
        # Updated every loop cycle by main.py calling hmi.refresh().
        sensor_frame = tk.LabelFrame(
            main_frame, text="Sensors", font=("Arial", 11, "bold"),
            bg="white", padx=10, pady=5
        )
        sensor_frame.pack(fill="x", padx=20, pady=5)

        # Temperature label — updated by refresh()
        self.temp_lbl = tk.Label(
            sensor_frame, text="Temp: --", font=("Arial", 14), bg="white"
        )
        self.temp_lbl.pack(anchor="w")

        # Humidity label — updated by refresh()
        self.hum_lbl = tk.Label(
            sensor_frame, text="Humidity: --", font=("Arial", 14), bg="white"
        )
        self.hum_lbl.pack(anchor="w")

        # Mode label — shows "LIVE" on Pi or "SIMULATION" on PC
        self.mode_lbl = tk.Label(
            sensor_frame, text="Mode: --", font=("Arial", 10), bg="white", fg="gray"
        )
        self.mode_lbl.pack(anchor="w")

        # ── SHELF BUTTONS (Open Shelf 1, 2, 3) ──
        # Each button opens a popup with 4 RGBP sliders for that shelf.
        # Matches the MOC from IssacsGenius.py — 3 shelves.
        shelf_frame = tk.Frame(main_frame, bg="white")
        shelf_frame.pack(pady=10)

        # ╔═══════════════════════════════════════════════════════════╗
        # ║  >>> CHANGE THIS: NUMBER OF SHELVES <<<                  ║
        # ║  Currently creates buttons for shelves 1, 2, 3.         ║
        # ║  Change range(1, 4) to range(1, N+1) for N shelves.     ║
        # ║  Also add matching entries in lights.py SHELF_CHANNELS.  ║
        # ╚═══════════════════════════════════════════════════════════╝
        for shelf_id in range(1, 4):  # <<< CHANGE for more/fewer shelves
            tk.Button(
                shelf_frame, text=f"Open Shelf {shelf_id}",
                font=("Arial", 12), width=20,
                command=lambda s=shelf_id: self._open_shelf_popup(s)
            ).pack(pady=8)

        # ── RELAY CONTROLS BUTTON ──
        # Opens a popup with 8 individual relay toggles + All ON/OFF.
        tk.Button(
            shelf_frame, text="Open Relay Controls",
            font=("Arial", 12), width=20, bg="lightblue",
            command=self._open_relay_popup
        ).pack(pady=15)

        # ── STATUS BAR (bottom) ──
        # Shows timestamp of last sensor update.
        self.status_lbl = tk.Label(
            self.root, text="Initializing...",
            font=("Arial", 9), bg="white", fg="gray"
        )
        self.status_lbl.pack(side="bottom", pady=5)

        # Fullscreen hint
        tk.Label(
            self.root, text="Press ESC to exit fullscreen",
            font=("Arial", 9), bg="white", fg="gray"
        ).pack(side="bottom")

    # ═══════════════════════════════════════════════════════════════
    # CLOCK — updates every 1 second
    # ═══════════════════════════════════════════════════════════════
    def _tick_clock(self):
        """Update the clock label and schedule the next update in 1000ms."""
        self.clock_lbl.config(text=strftime("%H:%M:%S %p"))
        self.root.after(1000, self._tick_clock)  # Reschedule every 1 second

    # ═══════════════════════════════════════════════════════════════
    # MASTER ON/OFF — toggles all relays
    # ═══════════════════════════════════════════════════════════════
    def _toggle_master(self):
        """
        Called when user clicks the Master ON/OFF button.
        Flips the master state and tells relay_mgr to set ALL relays.
        Also syncs the relay popup buttons if the popup is open.
        """
        self._master_on = not self._master_on
        if self._master_on:
            self.master_btn.config(text="Master ON", bg="green")
            self.relay_mgr.set_all(True)   # ← SENDS TO relays.py: all relays ON
        else:
            self.master_btn.config(text="Master OFF", bg="red")
            self.relay_mgr.set_all(False)  # ← SENDS TO relays.py: all relays OFF
        # Update relay popup buttons to match new state (if popup is open)
        self._sync_relay_buttons()

    # ═══════════════════════════════════════════════════════════════
    # RELAY POPUP — 8 relay buttons in 2-column grid
    # (matches HMIRelayTest.py and IssacsGenius.py MOC layout)
    # ═══════════════════════════════════════════════════════════════
    def _open_relay_popup(self):
        """
        Opens the relay control popup window.
        Layout matches the original MOC:
            - Title: "Relay Control Panel"
            - "All ON" + "All OFF" buttons at the top
            - 8 individual relay buttons in a 4-row × 2-column grid
            - Each button shows current state (ON/OFF) and is color-coded
        """
        # Clear old button references (in case popup was opened before)
        self._relay_buttons = []

        popup = tk.Toplevel(self.root)
        popup.title("Relay Controls")
        popup.configure(bg="lightgray")
        popup.geometry("520x480")

        # Popup title
        tk.Label(
            popup, text="Relay Control Panel",
            font=("Arial", 16, "bold"), bg="lightgray"
        ).pack(pady=10)

        # ── ALL ON / ALL OFF buttons ──
        # These call relay_mgr.set_all() for bulk control.
        ctrl = tk.Frame(popup, bg="lightgray")
        ctrl.pack(pady=5)
        tk.Button(
            ctrl, text="All ON", font=("Arial", 12),
            bg="green", fg="white", width=10,
            command=lambda: self._relay_set_all(True)  # ← SENDS TO relays.py
        ).pack(side=tk.LEFT, padx=5)
        tk.Button(
            ctrl, text="All OFF", font=("Arial", 12),
            bg="red", fg="white", width=10,
            command=lambda: self._relay_set_all(False)  # ← SENDS TO relays.py
        ).pack(side=tk.LEFT, padx=5)

        # ── 8 INDIVIDUAL RELAY TOGGLE BUTTONS ──
        # Arranged in a 4-row × 2-column grid (matches MOC layout).
        # Each button reads current state from relay_mgr.states[i].
        grid = tk.Frame(popup, bg="lightgray")
        grid.pack(pady=10)

        for i in range(8):
            # Read current state to initialize button correctly
            state = self.relay_mgr.states[i]  # ← READS FROM relays.py
            btn = tk.Button(
                grid,
                text=f"Relay {i+1}: {'ON' if state else 'OFF'}",
                font=("Arial", 12),
                bg="green" if state else "red",
                fg="white", width=18, height=2,
                command=lambda idx=i: self._toggle_relay(idx)  # ← SENDS TO relays.py
            )
            # Grid layout: row = i÷2 (0,0,1,1,2,2,3,3), col = i%2 (0,1,0,1,...)
            btn.grid(row=i // 2, column=i % 2, padx=10, pady=8)
            self._relay_buttons.append(btn)

    def _toggle_relay(self, idx):
        """
        Called when user clicks an individual relay button in the popup.
        Tells relay_mgr to toggle that relay, then syncs button appearance.

        Args:
            idx: relay index 0–7
        """
        self.relay_mgr.toggle(idx)  # ← SENDS TO relays.py: flip relay state
        self._sync_relay_buttons()

    def _relay_set_all(self, state):
        """
        Called by "All ON" / "All OFF" buttons in the relay popup.
        Tells relay_mgr to set every relay, then syncs buttons.

        Args:
            state: True = all ON, False = all OFF
        """
        self.relay_mgr.set_all(state)  # ← SENDS TO relays.py: bulk set
        self._sync_relay_buttons()

    def _sync_relay_buttons(self):
        """
        Update all relay popup button labels and colors to match
        the actual relay states in relay_mgr.states[].

        Called after any relay state change (toggle, set_all, master).
        If the popup isn't open (self._relay_buttons is empty), does nothing.
        """
        for i, btn in enumerate(self._relay_buttons):
            s = self.relay_mgr.states[i]  # ← READS FROM relays.py
            btn.config(
                text=f"Relay {i+1}: {'ON' if s else 'OFF'}",
                bg="green" if s else "red"
            )

    # ═══════════════════════════════════════════════════════════════
    # SHELF LED POPUP — RGBP sliders per shelf
    # (matches IssacsGenius.py / HMI.py MOC layout)
    # ═══════════════════════════════════════════════════════════════
    def _open_shelf_popup(self, shelf_id):
        """
        Opens a popup to control LED brightness for one shelf.
        Has 4 horizontal sliders: Red, Green, Blue, Purple.
        Each slider goes 0–100% and immediately drives the PWM output.

        Args:
            shelf_id: which shelf (1, 2, or 3)
        """
        popup = tk.Toplevel(self.root)
        popup.title(f"Shelf {shelf_id}")
        popup.configure(bg="yellow")  # Yellow background matches original MOC
        popup.geometry("520x350")

        # Popup title
        tk.Label(
            popup, text=f"Shelf {shelf_id} LEDs Intensity",
            font=("Arial", 15), bg="yellow"
        ).pack(pady=5)
        tk.Label(
            popup, text="Color Intensity Control",
            font=("Arial", 12), bg="yellow"
        ).pack(pady=5)

        # ╔═══════════════════════════════════════════════════════════╗
        # ║  >>> CHANGE THIS: SHELF LED COLORS <<<                   ║
        # ║  Each tuple is (display_label, color_key).               ║
        # ║  The color_key must match a key in SHELF_CHANNELS        ║
        # ║  in lights.py (currently: red, green, blue, purple).     ║
        # ║  Add or remove colors here AND in lights.py together.    ║
        # ╚═══════════════════════════════════════════════════════════╝
        colors = [
            ("Red Light",    "red"),      # <<< label + key for lights.py
            ("Green Light",  "green"),
            ("Blue Light",   "blue"),
            ("Purple Light", "purple"),
        ]

        # Create one slider row per color
        for label_text, color in colors:
            self._make_slider(popup, shelf_id, label_text, color)

    def _make_slider(self, parent, shelf_id, label_text, color):
        """
        Create one horizontal slider row for a single LED color channel.

        Layout per row:
            [Color Label]  [========= Slider =========]  [  75%  ]

        When the slider moves, it immediately calls:
            light_mgr.set_color(shelf_id, color, percent)
        which writes the PWM duty cycle to the PCA9685 channel.

        Args:
            parent:     the popup window (tk.Toplevel)
            shelf_id:   which shelf (1, 2, or 3)
            label_text: display text (e.g., "Red Light")
            color:      color key for lights.py (e.g., "red")
        """
        frame = tk.Frame(parent, bg="yellow")
        frame.pack(pady=8)

        # Color label on the left
        tk.Label(
            frame, text=label_text, font=("Arial", 10, "bold"),
            bg="yellow", width=12, anchor="w"
        ).pack(side="left")

        # Percentage label on the far right (updates as slider moves)
        pct_lbl = tk.Label(
            frame, text="0%", font=("Arial", 10, "bold"),
            bg="yellow", width=4
        )
        pct_lbl.pack(side="right", padx=8)

        # Tkinter variable bound to the slider
        var = tk.IntVar(value=0)

        def on_change(val, c=color, v=var, p=pct_lbl):
            """
            Called every time the slider moves.
            Updates the percentage label and sends the new value
            to light_mgr to update the physical PWM output.
            """
            pct = int(float(val))
            p.config(text=f"{pct}%")
            # ── THIS IS WHERE THE SLIDER VALUE GETS SENT TO HARDWARE ──
            self.light_mgr.set_color(shelf_id, c, pct)  # ← SENDS TO lights.py

        # The slider widget
        slider = tk.Scale(
            frame, from_=0, to=100, orient="horizontal",
            command=on_change,        # Called on every slider movement
            variable=var,             # Tkinter variable tracking the value
            bg="yellow",
            troughcolor=color,        # Slider track colored to match the LED
            activebackground=color,   # Thumb color when dragging
            showvalue=False,          # We show value in pct_lbl instead
            length=250, width=25      # Slider dimensions in pixels
        )
        slider.pack(side="right")

    # ═══════════════════════════════════════════════════════════════
    # REFRESH — called every control loop cycle by main.py
    # ═══════════════════════════════════════════════════════════════
    def refresh(self, temp, humidity, mode="LIVE"):
        """
        Update the sensor readout on the main screen.

        Called by main.py every loop cycle (default every 5 seconds):
            hmi.refresh(temp, hum, mode=mode)

        Args:
            temp:     current temperature in °C (from sensors.py)
            humidity: current humidity in % (from sensors.py)
            mode:     "LIVE" (on Pi) or "SIMULATION" (on PC)
        """
        self.temp_lbl.config(text=f"Temp: {temp:.1f} \u00b0C")
        self.hum_lbl.config(text=f"Humidity: {humidity:.1f} %")
        self.mode_lbl.config(text=f"Mode: {mode}")
        now = datetime.now().strftime("%H:%M:%S")
        self.status_lbl.config(text=f"Last update: {now}")
