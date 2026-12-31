import unicodedata
from concurrent.futures import ThreadPoolExecutor

from argon2 import PasswordHasher, Type
from argon2.exceptions import VerifyMismatchError

# OWASP's recommended minimum for Argon2id: 19 MiB of memory, 2 iterations, 1 lane.
# The settings are stored inside each hash, so changing them does not break old passwords.
_hasher = PasswordHasher(memory_cost=19 * 1024, time_cost=2, parallelism=1, type=Type.ID)

# Only these threads hash, and others wait for them. A thread keeps the memory it used, so hashing
# in the 40 threads that answer requests would fill a small server, even if they took turns.
_threads = ThreadPoolExecutor(max_workers=4, thread_name_prefix="hashing")


def hash_password(password: str) -> str:
    return _threads.submit(_hasher.hash, _normalise(password)).result()


def verify_password(password_hash: str | None, password: str) -> bool:
    """Check a password. Without a hash, do the same work and return False.

    Otherwise a fast answer would reveal that an address has no account.
    """
    try:
        _threads.submit(
            _hasher.verify, password_hash or _DUMMY_HASH, _normalise(password)
        ).result()
    except VerifyMismatchError:
        return False
    return password_hash is not None


def needs_rehash(password_hash: str) -> bool:
    """Whether the hash was made with older settings than the current ones."""
    return _hasher.check_needs_rehash(password_hash)


def _normalise(password: str) -> str:
    # Keyboards can send the same accented letter as different bytes.
    return unicodedata.normalize("NFKC", password)


_DUMMY_HASH = hash_password("not a real password")
