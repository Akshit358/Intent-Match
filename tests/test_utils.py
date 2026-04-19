"""Utility helpers."""

from app.utils.hashing import sha256_hex, stable_json


def test_stable_json_sorts_keys() -> None:
    a = stable_json({"z": 1, "a": {"b": 2, "a": 3}})
    b = stable_json({"a": {"a": 3, "b": 2}, "z": 1})
    assert a == b


def test_sha256_hex_deterministic() -> None:
    assert sha256_hex("intentmatch") == sha256_hex("intentmatch")
    assert sha256_hex("a") != sha256_hex("b")
