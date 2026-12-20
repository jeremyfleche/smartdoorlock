"""SQLite storage shared by the door (main.py) and the web dashboard (web/app.py).

Both programs open their own connection to the same file. WAL mode lets one
program read while the other writes.

Tables
  cards     authorised badges
  events    access log (badges, doorbell, exit button, remote openings)
  periods   free-access and lockdown time periods (edited in the dashboard)
  commands  orders from the dashboard to the door ("open")
  status    live state written by the door: heartbeat, locked/unlocked
"""
import sqlite3
from datetime import datetime, timedelta

from smartdoorlock import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS cards (
    uid        TEXT PRIMARY KEY,
    name       TEXT NOT NULL,
    role       TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'admin')),
    active     INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS events (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    ts     TEXT NOT NULL,   -- ISO timestamp, local time
    kind   TEXT NOT NULL,   -- badge | doorbell | exit | remote
    result TEXT NOT NULL,   -- granted | denied | pending | timeout
    uid    TEXT,            -- badge UID, if any
    name   TEXT,            -- badge owner, if known
    photo  TEXT,            -- photo path relative to data/, if any
    detail TEXT             -- reason: "badge", "unknown", "opened remotely"...
);
CREATE INDEX IF NOT EXISTS idx_events_ts ON events (ts);

CREATE TABLE IF NOT EXISTS periods (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    kind       TEXT NOT NULL CHECK (kind IN ('free', 'lockdown')),
    days       TEXT NOT NULL,   -- "0,1,2,3,4"  (0 = Monday)
    start_time TEXT NOT NULL,   -- "HH:MM"
    end_time   TEXT NOT NULL    -- "HH:MM", may be earlier than start (crosses midnight)
);

CREATE TABLE IF NOT EXISTS commands (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    ts     TEXT NOT NULL,
    action TEXT NOT NULL,       -- "open"
    done   INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS status (
    key     TEXT PRIMARY KEY,   -- "heartbeat" | "door"
    value   TEXT,
    updated TEXT NOT NULL
);
"""

ENTRY = "result = 'granted' AND kind != 'exit'"      # someone came in


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _since(days: int) -> str:
    return (datetime.now() - timedelta(days=days)).isoformat(timespec="seconds")


class Database:
    def __init__(self, path=config.DB_PATH):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, timeout=5)
        self.conn.row_factory = sqlite3.Row            # rows behave like dicts
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(SCHEMA)

    def close(self):
        self.conn.close()

    # --- Badges ---------------------------------------------------------------
    def add_card(self, uid: str, name: str, role: str = "user"):
        """Add a badge, or update it (and re-activate it) if it already exists."""
        self.conn.execute(
            """INSERT INTO cards (uid, name, role, active, created_at) VALUES (?, ?, ?, 1, ?)
               ON CONFLICT(uid) DO UPDATE SET name = excluded.name,
                                              role = excluded.role, active = 1""",
            (uid.upper(), name, role, _now()),
        )
        self.conn.commit()

    def set_active(self, uid: str, active: bool):
        self.conn.execute("UPDATE cards SET active = ? WHERE uid = ?", (int(active), uid.upper()))
        self.conn.commit()

    def set_role(self, uid: str, role: str):
        self.conn.execute("UPDATE cards SET role = ? WHERE uid = ?", (role, uid.upper()))
        self.conn.commit()

    def delete_card(self, uid: str):
        self.conn.execute("DELETE FROM cards WHERE uid = ?", (uid.upper(),))
        self.conn.commit()

    def find_card(self, uid: str):
        """Return the badge (active or not), or None if unknown."""
        return self.conn.execute("SELECT * FROM cards WHERE uid = ?", (uid.upper(),)).fetchone()

    def list_cards(self):
        return self.conn.execute("SELECT * FROM cards ORDER BY name").fetchall()

    # --- Access log -----------------------------------------------------------
    def log_event(self, kind, result, uid=None, name=None, photo=None, detail=None) -> int:
        cursor = self.conn.execute(
            "INSERT INTO events (ts, kind, result, uid, name, photo, detail) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (_now(), kind, result, uid, name, photo, detail),
        )
        self.conn.commit()
        return cursor.lastrowid

    def update_event(self, event_id: int, result: str, detail: str = None):
        """Used when the owner answers a ring (pending -> granted/denied/timeout)."""
        self.conn.execute(
            "UPDATE events SET result = ?, detail = COALESCE(?, detail) WHERE id = ?",
            (result, detail, event_id),
        )
        self.conn.commit()

    @staticmethod
    def _filters(kind, result):
        clauses, params = [], []
        if kind:
            clauses.append("kind = ?")
            params.append(kind)
        if result:
            clauses.append("result = ?")
            params.append(result)
        return (" WHERE " + " AND ".join(clauses)) if clauses else "", params

    def events(self, kind=None, result=None, limit=50, offset=0):
        where, params = self._filters(kind, result)
        return self.conn.execute(
            f"SELECT * FROM events{where} ORDER BY id DESC LIMIT ? OFFSET ?",
            (*params, limit, offset),
        ).fetchall()

    def count_events(self, kind=None, result=None) -> int:
        where, params = self._filters(kind, result)
        return self.conn.execute(f"SELECT COUNT(*) FROM events{where}", params).fetchone()[0]

    def recent_events(self, limit: int = 20):
        return self.events(limit=limit)

    def last_photo_event(self):
        return self.conn.execute(
            "SELECT * FROM events WHERE photo IS NOT NULL ORDER BY id DESC LIMIT 1"
        ).fetchone()

    def last_event_id(self) -> int:
        return self.conn.execute("SELECT COALESCE(MAX(id), 0) FROM events").fetchone()[0]

    # --- Statistics (for the dashboard) -----------------------------------------
    def today_summary(self) -> dict:
        start = datetime.now().replace(hour=0, minute=0, second=0).isoformat(timespec="seconds")
        row = self.conn.execute(
            f"""SELECT COALESCE(SUM({ENTRY}), 0)            AS entries,
                       COALESCE(SUM(result = 'denied'), 0)  AS denied,
                       COALESCE(SUM(kind = 'doorbell'), 0)  AS rings,
                       COALESCE(SUM(kind = 'exit'), 0)      AS exits
                FROM events WHERE ts >= ?""", (start,)).fetchone()
        return dict(row)

    def stats_by_hour(self, days: int = 30):
        rows = self.conn.execute(
            f"""SELECT CAST(substr(ts, 12, 2) AS INTEGER) AS hour,
                       SUM({ENTRY}) AS entries, SUM(result = 'denied') AS denied
                FROM events WHERE ts >= ? GROUP BY hour""", (_since(days),)).fetchall()
        hours = [{"label": f"{h:02d}", "entries": 0, "denied": 0} for h in range(24)]
        for row in rows:
            hours[row["hour"]].update(entries=row["entries"], denied=row["denied"])
        return hours

    def stats_by_weekday(self, days: int = 30):
        rows = self.conn.execute(
            f"""SELECT CAST(strftime('%w', ts) AS INTEGER) AS weekday,
                       SUM({ENTRY}) AS entries, SUM(result = 'denied') AS denied
                FROM events WHERE ts >= ? GROUP BY weekday""", (_since(days),)).fetchall()
        names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        week = [{"label": name, "entries": 0, "denied": 0} for name in names]
        for row in rows:                                  # SQLite: 0 = Sunday
            week[(row["weekday"] + 6) % 7].update(entries=row["entries"], denied=row["denied"])
        return week

    def stats_by_day(self, days: int = 14):
        rows = self.conn.execute(
            f"""SELECT date(ts) AS day, SUM({ENTRY}) AS entries, SUM(result = 'denied') AS denied
                FROM events WHERE ts >= ? GROUP BY day""", (_since(days),)).fetchall()
        found = {row["day"]: row for row in rows}
        result = []
        for offset in range(days - 1, -1, -1):
            day = (datetime.now() - timedelta(days=offset)).date()
            row = found.get(day.isoformat())
            result.append({"label": day.strftime("%d/%m"),
                           "entries": row["entries"] if row else 0,
                           "denied": row["denied"] if row else 0})
        return result

    def top_users(self, days: int = 30, limit: int = 5):
        return self.conn.execute(
            """SELECT name, COUNT(*) AS count FROM events
               WHERE kind = 'badge' AND result = 'granted' AND ts >= ?
               GROUP BY name ORDER BY count DESC LIMIT ?""", (_since(days), limit)).fetchall()

    # --- Time periods -----------------------------------------------------------
    def list_periods(self):
        return self.conn.execute("SELECT * FROM periods ORDER BY kind, start_time").fetchall()

    def add_period(self, kind: str, days, start: str, end: str):
        self.conn.execute(
            "INSERT INTO periods (kind, days, start_time, end_time) VALUES (?, ?, ?, ?)",
            (kind, ",".join(str(d) for d in sorted(days)), start, end),
        )
        self.conn.commit()

    def delete_period(self, period_id: int):
        self.conn.execute("DELETE FROM periods WHERE id = ?", (period_id,))
        self.conn.commit()

    def period_rules(self, kind: str):
        """Periods in the format used by access.py: [{"days": [...], "start", "end"}]."""
        rows = self.conn.execute("SELECT * FROM periods WHERE kind = ?", (kind,)).fetchall()
        return [{"days": [int(d) for d in row["days"].split(",")],
                 "start": row["start_time"], "end": row["end_time"]} for row in rows]

    # --- Commands from the dashboard to the door ---------------------------------
    def add_command(self, action: str):
        self.conn.execute("INSERT INTO commands (ts, action) VALUES (?, ?)", (_now(), action))
        self.conn.commit()

    def take_commands(self, max_age: float):
        """Return the new commands and mark them done. Commands older than
        max_age seconds are dropped (e.g. sent while the door program was off)."""
        rows = self.conn.execute(
            "SELECT id, ts, action FROM commands WHERE done = 0 ORDER BY id").fetchall()
        if not rows:
            return []
        self.conn.execute("UPDATE commands SET done = 1 WHERE id <= ?", (rows[-1]["id"],))
        self.conn.commit()
        oldest = datetime.now() - timedelta(seconds=max_age)
        return [row["action"] for row in rows if datetime.fromisoformat(row["ts"]) >= oldest]

    # --- Reset (dashboard, before a demo) -------------------------------------------
    def clear_events(self):
        """Delete the whole access log and pending commands; event ids restart at 1."""
        self.conn.execute("DELETE FROM events")
        self.conn.execute("DELETE FROM commands")
        self.conn.execute("DELETE FROM sqlite_sequence WHERE name IN ('events', 'commands')")
        self.conn.commit()

    def clear_cards(self):
        self.conn.execute("DELETE FROM cards")
        self.conn.commit()

    def clear_periods(self):
        self.conn.execute("DELETE FROM periods")
        self.conn.commit()

    # --- Live status ---------------------------------------------------------------
    def set_status(self, key: str, value: str):
        self.conn.execute(
            """INSERT INTO status (key, value, updated) VALUES (?, ?, ?)
               ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated = excluded.updated""",
            (key, value, _now()),
        )
        self.conn.commit()

    def get_status(self) -> dict:
        rows = self.conn.execute("SELECT * FROM status").fetchall()
        return {row["key"]: {"value": row["value"], "updated": row["updated"]} for row in rows}
