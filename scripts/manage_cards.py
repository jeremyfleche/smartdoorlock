"""Manage badges and read the access log. Run from the project root:

  python scripts/manage_cards.py add "Alice"            # then hold the badge on the reader
  python scripts/manage_cards.py add "Bob" --admin      # admin: opens even during lockdown
  python scripts/manage_cards.py add "Eve" --uid 13D3E938   # without the reader
  python scripts/manage_cards.py list
  python scripts/manage_cards.py disable 13D3E938
  python scripts/manage_cards.py enable 13D3E938
  python scripts/manage_cards.py log [-n 30]

Stop the main program before using "add" without --uid: only one program
can use the NFC reader at a time.
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # find the package

from smartdoorlock.db import Database  # noqa: E402


def wait_for_badge(timeout: float = 20) -> str:
    from smartdoorlock.hardware.nfc import NfcReader
    reader = NfcReader()
    print(f"Hold the badge on the reader ({timeout:.0f} s)...")
    end = time.time() + timeout
    while time.time() < end:
        uid = reader.read_uid(timeout=0.5)
        if uid:
            return uid
    sys.exit("No badge detected.")


def main():
    parser = argparse.ArgumentParser(description="Smart Door Lock - badges and log")
    commands = parser.add_subparsers(dest="command", required=True)

    add = commands.add_parser("add", help="add or update a badge")
    add.add_argument("name")
    add.add_argument("--admin", action="store_true", help="can open during lockdown")
    add.add_argument("--uid", help="badge UID (otherwise read it from the reader)")

    commands.add_parser("list", help="list the badges")
    for name in ("disable", "enable"):
        command = commands.add_parser(name, help=f"{name} a badge")
        command.add_argument("uid")

    log = commands.add_parser("log", help="show the last events")
    log.add_argument("-n", type=int, default=20)

    args = parser.parse_args()
    db = Database()

    if args.command == "add":
        uid = (args.uid or wait_for_badge()).upper()
        role = "admin" if args.admin else "user"
        db.add_card(uid, args.name, role)
        print(f"Added {args.name} ({role}) with badge {uid}")
    elif args.command == "list":
        for card in db.list_cards():
            state = "active" if card["active"] else "disabled"
            print(f"{card['uid']:<16} {card['name']:<20} {card['role']:<6} {state}")
    elif args.command in ("disable", "enable"):
        db.set_active(args.uid, args.command == "enable")
        print(f"Badge {args.uid.upper()} {args.command}d")
    elif args.command == "log":
        for event in db.recent_events(args.n):
            who = event["name"] or event["uid"] or "-"
            print(f"{event['ts']}  {event['kind']:<9} {event['result']:<8} "
                  f"{who:<18} {event['detail'] or ''}")
    db.close()


if __name__ == "__main__":
    main()
