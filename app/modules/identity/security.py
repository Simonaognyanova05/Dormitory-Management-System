import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

# One shared hasher with argon2's recommended default settings.
_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    """Turn a plain password into a hash that is safe to store in the database."""
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Check whether a plain password matches a stored hash."""
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


# A hash of a random password. Used when the email does not exist, so that a wrong
# email takes as long to check as a wrong password and does not reveal who is registered.
DUMMY_PASSWORD_HASH = hash_password(secrets.token_urlsafe(16))


def new_token() -> str:
    """A long random string for the session cookie or the CSRF token."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """The database keeps only this hash of the session token, never the token itself."""
    return hashlib.sha256(token.encode()).hexdigest()
