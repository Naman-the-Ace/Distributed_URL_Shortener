"""Base62 short-code generation.

Codes are drawn uniformly at random from the base62 alphabet rather than
derived by encoding a sequential auto-increment id. Sequential encoding
would need the row's id before the code could be computed (an awkward
two-phase insert) and would make codes trivially enumerable. Random
generation also lets custom aliases and generated codes share one
uniqueness check against the same `short_code` column, since either kind
of value can occupy it.

Collisions are checked by the caller (see app.services.url_service) and
are astronomically unlikely at the default length: 62**7 ≈ 3.5 * 10**12
possible codes.
"""

import secrets

ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"


def generate_short_code(length: int) -> str:
    if length <= 0:
        raise ValueError("length must be a positive integer")
    return "".join(secrets.choice(ALPHABET) for _ in range(length))
