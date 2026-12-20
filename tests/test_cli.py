"""Unit tests for Skald CLI routing, Prism v0.2 table, searchbox, and help output."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from skald import __version__
from skald import cli as skald_cli
from skald.cli import main
from skald.ui import ui

SAMPLE_VOICES = [
    {
        "name": "en-US-TestAlphaNeural",
        "locale": "en-US",
        "gender": "Female",
        "friendly": "Microsoft TestAlpha Online (Natural)",
    },
    {
        "name": "nl-NL-TestBetaNeural",
        "locale": "nl-NL",
        "gender": "Male",
        "friendly": "Microsoft TestBeta Online (Natural)",
    },
]


@pytest.fixture(autouse=True)
def _reset_ui_mode():
    """Ensure Prism UI agent/json/toon state does not leak between CLI tests."""
    ui.set_agent_mode(agent=False, json_output=False, toon_output=False)
    ui.set_color_mode("never")
    yield
    ui.set_agent_mode(agent=False, json_output=False, toon_output=False)
    ui.set_color_mode("auto")


def test_cli_version(capsys) -> None:
    ret = main(["--version"])
    assert ret == 0
    captured = capsys.readouterr()
    assert f"skald {__version__}" in captured.out


def test_cli_help_uses_print_help(monkeypatch, capsys) -> None:
    called = 0
    orig_print_help = ui.print_help

    def spy_print_help(**kwargs: Any) -> None:
        nonlocal called
        called += 1
        orig_print_help(**kwargs)

    monkeypatch.setattr(ui, "print_help", spy_print_help)

    for argv in (["--help"], ["-h"], ["help"], []):
        ret = main(argv)
        assert ret == 0
        out = capsys.readouterr().out
        assert "Arctic Oral Companion" in out
        assert "narrate, recite" in out
        assert "voices" in out

    assert called == 4


def test_cli_voices_table_no_duplicate_output(monkeypatch, capsys) -> None:
    async def fake_query_voices(locale=None, gender=None):
        return list(SAMPLE_VOICES)

    monkeypatch.setattr(skald_cli, "query_voices", fake_query_voices)

    ret = main(["voices"])
    assert ret == 0
    out = capsys.readouterr().out

    # Verify table content rendered once (never print(ui.table(...)))
    assert "Skald Neural Voices" in out
    assert "Recommended Arctic Narrators" in out
    assert out.count("en-US-TestAlphaNeural") == 1
    assert out.count("nl-NL-TestBetaNeural") == 1


def test_cli_voices_json_output(monkeypatch, capsys) -> None:
    async def fake_query_voices(locale=None, gender=None):
        return list(SAMPLE_VOICES)

    monkeypatch.setattr(skald_cli, "query_voices", fake_query_voices)

    ret = main(["voices", "--json"])
    assert ret == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "ok"
    assert payload["total_voices"] == 2
    assert payload["voices"][0]["name"] == "en-US-TestAlphaNeural"


def test_cli_voices_pick_uses_searchbox(monkeypatch, capsys) -> None:
    async def fake_query_voices(locale=None, gender=None):
        return list(SAMPLE_VOICES)

    monkeypatch.setattr(skald_cli, "query_voices", fake_query_voices)

    seen_options: list[Any] = []

    def fake_searchbox(title="Search", options=(), **kwargs: Any):
        seen_options.extend(options)
        return "nl-NL-TestBetaNeural"

    monkeypatch.setattr(ui, "searchbox", fake_searchbox)

    ret = main(["voices", "--pick"])
    assert ret == 0
    assert len(seen_options) == 2
    out = capsys.readouterr().out
    assert "nl-NL-TestBetaNeural" in out


def test_cli_voices_pick_cancel(monkeypatch) -> None:
    async def fake_query_voices(locale=None, gender=None):
        return list(SAMPLE_VOICES)

    monkeypatch.setattr(skald_cli, "query_voices", fake_query_voices)
    monkeypatch.setattr(ui, "searchbox", lambda *a, **kw: None)

    ret = main(["voices", "--pick"])
    assert ret == 0


def test_cli_narrate_pick_voice_uses_searchbox(tmp_path: Path, monkeypatch) -> None:
    transcript = tmp_path / "chapter.md"
    transcript.write_text("# Chapter 1\nHello world.", encoding="utf-8")
    out_m4b = tmp_path / "chapter.m4b"
    out_mp3 = tmp_path / "chapter.mp3"
    out_m4b.write_bytes(b"fake-m4b")
    out_mp3.write_bytes(b"fake-mp3")

    async def fake_query_voices(locale=None, gender=None):
        return list(SAMPLE_VOICES)

    captured_voice: list[str] = []

    async def fake_synthesize(**kwargs: Any):
        captured_voice.append(kwargs["voice"])
        return out_m4b, out_mp3

    monkeypatch.setattr(skald_cli, "check_ffmpeg", lambda: True)
    monkeypatch.setattr(skald_cli, "query_voices", fake_query_voices)
    monkeypatch.setattr(skald_cli, "synthesize_transcript", fake_synthesize)
    monkeypatch.setattr(ui, "searchbox", lambda *a, **kw: "en-US-TestAlphaNeural")

    ret = main(["narrate", str(transcript), "--pick-voice"])
    assert ret == 0
    assert captured_voice == ["en-US-TestAlphaNeural"]
