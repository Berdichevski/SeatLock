import asyncio
import sys

from sqlalchemy import select

from app.core.security import hash_password
from app.db.models.entities import User, UserRole
from app.db.session import SessionFactory, engine


async def create_admin(email: str, password: str) -> None:
    if len(password) < 8:
        raise ValueError("Password must contain at least 8 characters")
    async with SessionFactory() as session:
        result = await session.execute(select(User).where(User.email == email.lower()))
        user = result.scalar_one_or_none()
        if user:
            user.role = UserRole.ADMIN
            user.password_hash = hash_password(password)
            user.is_active = True
        else:
            user = User(
                email=email.lower(),
                password_hash=hash_password(password),
                first_name="SeatLock",
                last_name="Administrator",
                role=UserRole.ADMIN,
                is_active=True,
                is_verified=True,
            )
            session.add(user)
        await session.commit()
    await engine.dispose()


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: python -m scripts.create_admin EMAIL PASSWORD")
    asyncio.run(create_admin(sys.argv[1], sys.argv[2]))
