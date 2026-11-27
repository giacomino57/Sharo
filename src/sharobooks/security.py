import bcrypt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

password_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, stored_hash: str) -> tuple[bool, str | None]:
    if stored_hash.startswith(("$2a$", "$2b$", "$2y$")):
        try:
            valid = bcrypt.checkpw(password.encode("utf-8"), stored_hash.encode("ascii"))
        except (ValueError, UnicodeEncodeError):
            return False, None
        return valid, hash_password(password) if valid else None

    if stored_hash.startswith("$argon2"):
        try:
            valid = password_hasher.verify(stored_hash, password)
        except (InvalidHashError, VerificationError, VerifyMismatchError):
            return False, None
        updated_hash = password_hasher.hash(password) if password_hasher.check_needs_rehash(stored_hash) else None
        return valid, updated_hash

    return False, None

