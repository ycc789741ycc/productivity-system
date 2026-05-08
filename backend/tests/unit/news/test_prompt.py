from __future__ import annotations

from productivity_system.news.summarizer._prompt import parse_bullets


def test_parse_bullets_plain_json() -> None:
    raw = '["one", "two", "three"]'
    assert parse_bullets(raw) == ["one", "two", "three"]


def test_parse_bullets_caps_at_max() -> None:
    raw = '["a","b","c","d","e","f","g"]'
    assert parse_bullets(raw) == ["a", "b", "c", "d", "e"]


def test_parse_bullets_dedupes_case_insensitive() -> None:
    raw = '["Hello", "hello", "World"]'
    assert parse_bullets(raw) == ["Hello", "World"]


def test_parse_bullets_extracts_array_from_prose() -> None:
    raw = 'Sure, here are the bullets: ["x", "y"] — hope that helps.'
    assert parse_bullets(raw) == ["x", "y"]


def test_parse_bullets_returns_empty_for_invalid() -> None:
    assert parse_bullets("nothing here") == []
    assert parse_bullets("{}") == []
    assert parse_bullets('["", "  "]') == []
