"""Smart Door Lock - web dashboard (Flask).

Run from the project root:   python -m web.app
Then open http://sdu-drone.local:8000

The dashboard never touches the hardware: it reads and writes the SQLite
database shared with the door program. To open the door it writes a command
that main.py executes on its next loop.
"""
import hmac
import re
import secrets
from datetime import datetime
from functools import wraps
from pathlib import PurePath

from flask import (Flask, abort, flash, g, jsonify, redirect, render_template,
                   request, send_from_directory, session, url_for)

from smartdoorlock import config
from smartdoorlock.db import Database

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)          # sessions end when the dashboard restarts
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")

DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
KINDS = ("badge", "doorbell", "exit", "remote")
RESULTS = ("granted", "denied", "pending", "timeout")
TIME_FORMAT = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
UID_FORMAT = re.compile(r"^[0-9A-F]{4,20}$")
PER_PAGE = 50
HEARTBEAT_TIMEOUT = 15          # seconds without heartbeat -> door program offline


# --- Database: one connection per request ------------------------------------
def db() -> Database:
    if "db" not in g:
        g.db = Database()
    return g.db


@app.teardown_appcontext
def close_db(_error):
    database = g.pop("db", None)
    if database:
        database.close()


# --- Security: login + CSRF token on every form ---------------------------------
def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapper


@app.before_request
def check_csrf():
    """Every POST form must send back the secret token stored in the session,
    so another website cannot make the browser open the door."""
    if request.method == "POST":
        token = session.get("csrf", "")
        if not token or not hmac.compare_digest(token, request.form.get("csrf", "")):
            abort(400, "Invalid form token - reload the page.")


@app.context_processor
def template_globals():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return {"csrf": session["csrf"], "day_names": DAY_NAMES}


@app.template_filter("photo_url")
def photo_url(photo):
    return url_for("photo", name=PurePath(photo).name) if photo else None


@app.template_filter("time")
def format_time(ts):
    return datetime.fromisoformat(ts).strftime("%d/%m %H:%M:%S")


# --- Helpers -------------------------------------------------------------------------
def door_status() -> dict:
    status = db().get_status()
    heartbeat = status.get("heartbeat")
    online = bool(heartbeat) and (
        datetime.now() - datetime.fromisoformat(heartbeat["updated"])
    ).total_seconds() < HEARTBEAT_TIMEOUT
    door = status.get("door", {}).get("value", "unknown") if online else "offline"
    return {"online": online, "door": door, "last_event_id": db().last_event_id()}


def clean_uid(raw: str) -> str:
    return re.sub(r"[\s:\-]", "", raw or "").upper()


# --- Login ---------------------------------------------------------------------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        password = request.form.get("password", "")
        if config.DASHBOARD_PASSWORD and hmac.compare_digest(password, config.DASHBOARD_PASSWORD):
            session.clear()
            session["logged_in"] = True
            target = request.args.get("next", "")
            if not target.startswith("/") or target.startswith("//"):
                target = url_for("index")
            return redirect(target)
        flash("Wrong password.", "error")
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


# --- Overview --------------------------------------------------------------------------
@app.route("/")
@login_required
def index():
    return render_template("index.html", status=door_status(), today=db().today_summary(),
                           events=db().events(limit=8), last_photo=db().last_photo_event())


@app.route("/open", methods=["POST"])
@login_required
def open_door():
    if not door_status()["online"]:
        flash("The door program is offline: cannot open.", "error")
    else:
        db().add_command("open")
        flash("Opening the door...", "success")
    return redirect(url_for("index"))


@app.route("/api/status")
@login_required
def api_status():
    """Polled by the pages every few seconds to refresh when something happens."""
    return jsonify(door_status())


@app.route("/photos/<name>")
@login_required
def photo(name):
    return send_from_directory(config.PHOTO_DIR, name)


# --- Access log ---------------------------------------------------------------------
@app.route("/log")
@login_required
def log_page():
    kind = request.args.get("kind") if request.args.get("kind") in KINDS else None
    result = request.args.get("result") if request.args.get("result") in RESULTS else None
    page = max(request.args.get("page", 1, type=int), 1)
    total = db().count_events(kind, result)
    events = db().events(kind, result, limit=PER_PAGE, offset=(page - 1) * PER_PAGE)
    pages = max((total + PER_PAGE - 1) // PER_PAGE, 1)
    return render_template("log.html", events=events, kind=kind, result=result, page=page,
                           pages=pages, total=total, kinds=KINDS, results=RESULTS)


@app.route("/reset", methods=["POST"])
@login_required
def reset_data():
    """Erase the chosen data, e.g. to start a demo with a clean dashboard."""
    if request.form.get("confirm", "").strip().upper() != "RESET":
        flash('Nothing deleted: type RESET in the confirmation field.', "error")
        return redirect(url_for("log_page"))
    erased = []
    if request.form.get("events"):
        db().clear_events()
        for photo_file in config.PHOTO_DIR.glob("*.jpg"):
            photo_file.unlink(missing_ok=True)
        erased.append("access log and photos")
    if request.form.get("cards"):
        db().clear_cards()
        erased.append("badges")
    if request.form.get("periods"):
        db().clear_periods()
        erased.append("schedule")
    if erased:
        flash("Deleted: " + ", ".join(erased) + ".", "success")
    else:
        flash("Nothing selected: nothing deleted.", "error")
    return redirect(url_for("log_page"))


# --- Statistics -----------------------------------------------------------------------
@app.route("/stats")
@login_required
def stats():
    days = request.args.get("days", 30, type=int)
    days = days if days in (7, 30, 90) else 30
    charts = {
        "hour": db().stats_by_hour(days),
        "weekday": db().stats_by_weekday(days),
        "day": db().stats_by_day(min(days, 30)),
    }
    maxima = {name: max([1] + [max(r["entries"], r["denied"]) for r in rows])
              for name, rows in charts.items()}
    return render_template("stats.html", days=days, charts=charts, maxima=maxima,
                           top=db().top_users(days))


# --- Badges ------------------------------------------------------------------------------
@app.route("/badges")
@login_required
def badges():
    return render_template("badges.html", cards=db().list_cards(),
                           prefill_uid=clean_uid(request.args.get("uid", "")))


@app.route("/badges/add", methods=["POST"])
@login_required
def badge_add():
    uid = clean_uid(request.form.get("uid"))
    name = request.form.get("name", "").strip()
    role = "admin" if request.form.get("role") == "admin" else "user"
    if not UID_FORMAT.match(uid):
        flash("The UID must be 4 to 20 hexadecimal characters (e.g. 31BF936E).", "error")
    elif not 1 <= len(name) <= 30:
        flash("The name must be 1 to 30 characters long.", "error")
    else:
        db().add_card(uid, name, role)
        flash(f"Badge {uid} added for {name}.", "success")
    return redirect(url_for("badges"))


@app.route("/badges/<uid>/<action>", methods=["POST"])
@login_required
def badge_action(uid, action):
    card = db().find_card(uid)
    if card is None:
        abort(404)
    if action == "toggle":
        db().set_active(uid, not card["active"])
    elif action == "role":
        db().set_role(uid, "user" if card["role"] == "admin" else "admin")
    elif action == "delete":
        db().delete_card(uid)
        flash(f"Badge {uid} deleted.", "success")
    else:
        abort(404)
    return redirect(url_for("badges"))


# --- Schedule -------------------------------------------------------------------------
@app.route("/schedule")
@login_required
def schedule():
    periods = [dict(p, day_list=[int(d) for d in p["days"].split(",")])
               for p in db().list_periods()]
    return render_template("schedule.html", periods=periods)


@app.route("/schedule/add", methods=["POST"])
@login_required
def schedule_add():
    kind = request.form.get("kind")
    days = sorted({int(d) for d in request.form.getlist("days") if d.isdigit() and int(d) < 7})
    start, end = request.form.get("start", ""), request.form.get("end", "")
    if kind not in ("free", "lockdown"):
        flash("Choose a period type.", "error")
    elif not days:
        flash("Choose at least one day.", "error")
    elif not (TIME_FORMAT.match(start) and TIME_FORMAT.match(end)) or start == end:
        flash("Times must be HH:MM, and the start must differ from the end.", "error")
    else:
        db().add_period(kind, days, start, end)
        flash("Period added. The door applies it within a few seconds.", "success")
    return redirect(url_for("schedule"))


@app.route("/schedule/<int:period_id>/delete", methods=["POST"])
@login_required
def schedule_delete(period_id):
    db().delete_period(period_id)
    return redirect(url_for("schedule"))


def main():
    if not config.DASHBOARD_PASSWORD:
        raise SystemExit("Set DASHBOARD_PASSWORD in the .env file first.")
    app.run(host=config.WEB_HOST, port=config.WEB_PORT)


if __name__ == "__main__":
    main()
