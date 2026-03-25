"""
database.py — SQLite Logging Module
=====================================
PURPOSE:
    Stores timestamped sensor readings (temperature + humidity) in a local
    SQLite database file. This is the "Log" stage of the control loop.

    SQLite is file-based (no server needed), which is perfect for a Pi.
    The database file lives in the same directory as the Python scripts
    unless you change the path below.

TABLE SCHEMA:
    readings:
        timestamp   TEXT   — ISO-8601 datetime string (e.g., "2026-03-23T14:30:05.123456")
        temperature REAL   — degrees Celsius from SHT31D sensor
        humidity    REAL   — percent relative humidity from SHT31D sensor

DATA FLOW:
    main.py calls  db.log(temp, humidity)  every control loop cycle.
    The data accumulates over time. Use  db.recent(n)  to pull the
    last n readings (useful for debugging, trending, or HMI display).

DEPENDENCIES:
    Python standard library only (sqlite3, datetime). No Pi-specific imports.
"""

import sqlite3
from datetime import datetime


# ╔═══════════════════════════════════════════════════════════════════════╗
# ║  >>> CHANGE THIS: DATABASE FILE PATH <<<                            ║
# ║  The default path is "sensor_data.db" in the current working dir.   ║
# ║  On the Pi, this will be wherever you run main.py from.             ║
# ║  Change this in the Database() constructor call in main.py,         ║
# ║  e.g.:  db = Database("/home/pi/data/sensor_data.db")               ║
# ╚═══════════════════════════════════════════════════════════════════════╝
DEFAULT_DB_PATH = "sensor_data.db"


class Database:
    """
    Simple SQLite wrapper for logging sensor readings.

    Public interface:
        .log(temp, humidity)  — insert one reading with current timestamp
        .recent(n)            — return last n readings as list of tuples
        .close()              — close the database connection (call on shutdown)
    """

    def __init__(self, path=DEFAULT_DB_PATH):
        """
        Open (or create) the SQLite database and ensure the readings table exists.

        Args:
            path: file path for the .db file. Defaults to DEFAULT_DB_PATH above.

        check_same_thread=False is required because Tkinter's mainloop and
        our control loop may access the DB from the same thread context,
        but SQLite's default thread safety check can interfere.
        """
        self.db = sqlite3.connect(path, check_same_thread=False)

        # Create the readings table if it doesn't already exist.
        # IF NOT EXISTS means this is safe to run every time — it won't
        # destroy existing data if the table already exists from a previous run.
        self.db.execute("""
            CREATE TABLE IF NOT EXISTS readings (
                timestamp   TEXT,
                temperature REAL,
                humidity    REAL
            )
        """)
        self.db.commit()  # Flush the CREATE TABLE to disk

    def log(self, temp, humidity):
        """
        Insert one sensor reading with the current timestamp.

        Called by main.py every control loop cycle (default every 5 seconds).
        Uses parameterized query (?,?,?) to prevent SQL injection and
        handle special characters safely.

        Args:
            temp:     temperature in °C (float)
            humidity: relative humidity in % (float)
        """
        self.db.execute(
            "INSERT INTO readings VALUES (?,?,?)",
            (datetime.now().isoformat(), temp, humidity)  # ISO-8601 timestamp
        )
        self.db.commit()  # Flush to disk immediately so no data is lost on crash

    def recent(self, n=10):
        """
        Return the last n sensor readings, newest first.

        Returns:
            list of tuples: [(timestamp, temp, humidity), ...]

        Useful for debugging, trend display, or HMI history view.
        """
        cur = self.db.execute(
            "SELECT * FROM readings ORDER BY timestamp DESC LIMIT ?", (n,)
        )
        return cur.fetchall()

    def close(self):
        """
        Close the database connection cleanly.
        Called by main.py on shutdown (after mainloop exits).
        """
        self.db.close()
