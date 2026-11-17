"""Provision a password for an existing authorized AIAE workspace user.

Passwords are read interactively rather than from command-line arguments or logs.
Changing a password increments its version and invalidates previously issued JWTs.
"""

import argparse
import asyncio
from getpass import getpass

from pydantic import TypeAdapter
from sqlalchemy import select

from config.v1.foundation_config import foundation_config
from core.v1.services.auth import hash_password
from model.api.v1.auth import Username
from model.database.v1 import AccessAssignment, User, Workspace
from utils.v1.connections import database
from utils.v1.enum import AssignmentStatus, UserStatus


async def set_password(email: str, password: str, username: str | None = None) -> None:
    """Set an Argon2 hash only for one existing active workspace identity."""
    encoded = await hash_password(password)
    normalized_username = (
        TypeAdapter(Username).validate_python(username)
        if username is not None
        else None
    )
    await database.connect()
    try:
        async with database.session() as session:
            users = (
                await session.scalars(
                    select(User)
                    .join(AccessAssignment, AccessAssignment.user_id == User.id)
                    .join(Workspace, Workspace.id == AccessAssignment.workspace_id)
                    .where(
                        User.email == email.strip().lower(),
                        User.status == UserStatus.ACTIVE,
                        AccessAssignment.system_id.is_(None),
                        AccessAssignment.status == AssignmentStatus.ACTIVE,
                        Workspace.workspace_key == foundation_config.AIAE_WORKSPACE_KEY,
                        Workspace.environment
                        == foundation_config.AIAE_WORKSPACE_ENVIRONMENT,
                    )
                    .distinct()
                )
            ).all()
            if len(users) != 1:
                raise ValueError("Exactly one active workspace account is required.")
            users[0].password_hash = encoded
            if normalized_username is not None:
                users[0].username = normalized_username
            users[0].password_version += 1
            await session.commit()
        print("Password set; previous JWT sessions are invalidated.")
    finally:
        await database.disconnect()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", required=True)
    parser.add_argument(
        "--username", help="Optional login username for the existing account."
    )
    args = parser.parse_args()
    first = getpass("Password: ")
    if first != getpass("Confirm password: "):
        parser.error("Passwords do not match.")
    asyncio.run(set_password(args.email, first, args.username))
