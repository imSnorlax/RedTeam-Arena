"""Operator commands are available only inside the local lab."""
import argparse
import secrets

from . import create_app
from .db import db, digest, reset
from .registry import REGISTRY


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("reset")
    commands.add_parser("integration-token")
    promote = commands.add_parser("promote")
    promote.add_argument("email")
    setting = commands.add_parser("scenario")
    setting.add_argument("id", choices=REGISTRY)
    setting.add_argument("mode", choices=("baseline", "remediated", "disabled"))
    args = parser.parse_args()
    with create_app().app_context():
        conn = db()
        conn.execute("BEGIN IMMEDIATE")
        if args.action == "reset":
            reset(conn)
            message = "Reset complete."
        elif args.action == "integration-token":
            message = secrets.token_urlsafe(32)
            conn.execute("UPDATE state SET integration_hash=? WHERE id=1", (digest(message),))
        elif args.action == "promote":
            if not conn.execute("UPDATE users SET admin=1 WHERE email=? AND active=1", (args.email.lower(),)).rowcount:
                parser.error("Register an active lab account first.")
            conn.execute("DELETE FROM sessions WHERE user_id=(SELECT id FROM users WHERE email=?)", (args.email.lower(),))
            message = "Administrator enabled. Sign in again."
        else:
            conn.execute("UPDATE scenarios SET mode=? WHERE id=?", (args.mode, args.id))
            message = f"{args.id} set to {args.mode}."
        conn.commit()
        print(message)


if __name__ == "__main__":
    main()
