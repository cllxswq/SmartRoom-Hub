"""Measurement history (SQLite). One row per minute, to go easy on the SD card."""
import sqlite3
import threading

KEEP_S = 30 * 86400


class Store:
    def __init__(self, path):
        self.lock = threading.Lock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS samples (ts INTEGER PRIMARY KEY, temp REAL, hum REAL)")

    def add(self, ts, temp, hum):
        with self.lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO samples VALUES (?,?,?)", (int(ts), temp, hum))
            self.db.execute("DELETE FROM samples WHERE ts < ?", (int(ts) - KEEP_S,))

    def history(self, now, hours, points=144):
        """Splits the range into equal buckets and returns the average of each."""
        step = max(60, int(hours * 3600 / points))
        with self.lock:
            rows = self.db.execute(
                "SELECT ts/?*?, ROUND(AVG(temp),2), ROUND(AVG(hum),1) FROM samples "
                "WHERE ts > ? AND ts <= ? GROUP BY ts/? ORDER BY 1",
                (step, step, int(now - hours * 3600), int(now), step)).fetchall()
        return {"step": step, "rows": rows}

    def close(self):
        with self.lock:
            self.db.close()
