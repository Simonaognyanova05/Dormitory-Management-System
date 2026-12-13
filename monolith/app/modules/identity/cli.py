"""Manage admin accounts from the terminal. Admins can never be created through the website.

Examples (run in the monolith/ folder):

    .venv\\Scripts\\python.exe -m app.modules.identity.cli create-admin admin@tu-sofia.bg "Ivan Ivanov"
    .venv\\Scripts\\python.exe -m app.modules.identity.cli make-admin student@tu-sofia.bg --medical

The password is asked for without showing it, so it does not stay in the terminal history.
"""

import argparse
import getpass
import sys

from pydantic import ValidationError

from app.common.errors import ApiError
from app.db import SessionLocal
from app.modules.identity import service
from app.modules.identity.schemas import RegisterRequest


def ask_password() -> str:
    password = getpass.getpass("Password (at least 8 characters): ")
    if password != getpass.getpass("Repeat the password: "):
        raise SystemExit("Error: the passwords do not match.")
    return password


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="identity-cli", description="Manage admin accounts.")
    commands = parser.add_subparsers(dest="command", required=True)

    create = commands.add_parser("create-admin", help="create a new admin account")
    create.add_argument("email")
    create.add_argument("full_name")
    create.add_argument("--medical", action="store_true", help="may see medical documents")

    make = commands.add_parser("make-admin", help="turn an existing user into an admin")
    make.add_argument("email")
    make.add_argument(
        "--medical",
        action="store_true",
        help="may see medical documents (without it, medical access is removed)",
    )

    args = parser.parse_args(argv)

    try:
        with SessionLocal() as db:
            if args.command == "create-admin":
                data = RegisterRequest(
                    email=args.email, password=ask_password(), full_name=args.full_name
                )
                user = service.create_admin(db, data, can_view_medical=args.medical)
            else:
                user = service.make_admin(db, args.email, can_view_medical=args.medical)
    except ValidationError as error:
        problems = ", ".join(str(e["loc"][0]) + ": " + e["msg"] for e in error.errors())
        print(f"Error: {problems}", file=sys.stderr)
        return 1
    except ApiError as error:
        print(f"Error: {error.message}", file=sys.stderr)
        return 1

    medical = "yes" if user.can_view_medical else "no"
    print(f"OK: {user.email} is now an admin (medical documents: {medical}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
