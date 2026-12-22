import unicodedata

from argon2 import PasswordHasher, Type

# OWASP's recommended minimum for Argon2id: 19 MiB of memory, 2 iterations, 1 lane.
# The settings are stored inside each hash, so changing them does not break old passwords.
_hasher = PasswordHasher(memory_cost=19 * 1024, time_cost=2, parallelism=1, type=Type.ID)


def hash_password(password: str) -> str:
    return _hasher.hash(_normalise(password))


def _normalise(password: str) -> str:
    # Keyboards can send the same accented letter as different bytes.
    return unicodedata.normalize("NFKC", password)
