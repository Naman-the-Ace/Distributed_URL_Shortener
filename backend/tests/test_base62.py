import pytest

from app.utils.base62 import ALPHABET, generate_short_code


def test_generates_requested_length():
    assert len(generate_short_code(10)) == 10
    assert len(generate_short_code(1)) == 1


def test_uses_only_base62_alphabet():
    code = generate_short_code(300)
    assert all(ch in ALPHABET for ch in code)


@pytest.mark.parametrize("length", [0, -1, -10])
def test_rejects_non_positive_length(length):
    with pytest.raises(ValueError):
        generate_short_code(length)


def test_generates_distinct_codes_across_many_calls():
    # Not proof of uniqueness (collisions are handled by the caller's
    # retry loop in url_service.create_short_url) - just a sanity check
    # that this isn't accidentally low-entropy or constant.
    codes = {generate_short_code(7) for _ in range(500)}
    assert len(codes) == 500
