from __future__ import annotations

import bcrypt

from app.services.auth_db import AuthDB
from app.services.auth_providers.base import AuthResult


# L-f: hash dummy konstan (dibuat sekali) supaya user tak ada / tanpa kredensial
# tetap menjalankan bcrypt.checkpw — tanpa ini respons cepat membocorkan
# keberadaan username (timing oracle).
_DUMMY_HASH = bcrypt.hashpw(b"isf-dummy-password", bcrypt.gensalt())


class PasswordProvider:
    name = "password"

    def __init__(self, db: AuthDB):
        self.db = db

    @property
    def is_available(self) -> bool:
        return True

    @staticmethod
    def _burn_dummy(password: str) -> None:
        try:
            bcrypt.checkpw(password.encode("utf-8"), _DUMMY_HASH)
        except ValueError:
            pass

    async def authenticate(self, username: str, password: str) -> AuthResult | None:
        user = await self.db.get_user_by_username(username)
        if not user:
            self._burn_dummy(password)
            return None
        password_hash = await self.db.get_password_hash(user["id"])
        if not password_hash:
            self._burn_dummy(password)
            return None
        try:
            if not bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8")):
                return None
        except ValueError:
            return None
        return AuthResult(user_id=user["id"], provider=self.name)
