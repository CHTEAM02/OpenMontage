"""Supertonic TTS: input mapping, reproducibility and selector routing, without the model."""

import numpy as np
import pytest

from tools.audio import supertonic_tts
from tools.audio.supertonic_tts import SupertonicTTS
from tools.audio.tts_selector import TTSSelector
from tools.base_tool import ToolStatus


class FakeEngine:
    def __init__(self):
        self.calls = []

    def get_voice_style(self, voice):
        return voice

    def synthesize(self, text, **kwargs):
        self.calls.append({"text": text, "noise": np.random.randn(), **kwargs})
        return np.zeros((1, 10)), np.array([1.5])

    def save_audio(self, wav, path):
        with open(path, "wb") as f:
            f.write(b"RIFF")


@pytest.fixture
def engine(monkeypatch):
    fake = FakeEngine()
    monkeypatch.setattr(supertonic_tts, "_load_engine", lambda: fake)
    monkeypatch.setattr(SupertonicTTS, "get_status", lambda self: ToolStatus.AVAILABLE)
    return fake


def run(tmp_path, **inputs):
    return SupertonicTTS().execute(
        {"text": "오늘은 제헌절입니다.", "output_path": str(tmp_path / "out.wav"), **inputs}
    )


def test_unavailable_without_package(monkeypatch):
    monkeypatch.setattr(supertonic_tts.importlib.util, "find_spec", lambda name: None)
    result = SupertonicTTS().execute({"text": "안녕하세요"})
    assert not result.success
    assert "pip install supertonic" in result.error


@pytest.mark.parametrize(
    "inputs, expected",
    [
        ({}, "ko"),
        ({"text": "Hello."}, "na"),
        ({"text": "Hello.", "language_code": "en-US"}, "en"),
        ({"language_code": "ko_KR"}, "ko"),
    ],
)
def test_language(engine, tmp_path, inputs, expected):
    assert run(tmp_path, **inputs).success
    assert engine.calls[0]["lang"] == expected


def test_selector_aliases(engine, tmp_path):
    result = run(tmp_path, voice_id="M4", speaking_rate=1.2)
    assert result.success
    assert engine.calls[0]["voice_style"] == "M4"
    assert engine.calls[0]["speed"] == 1.2


def test_seed_is_reproducible_and_leaves_global_state_alone(engine, tmp_path):
    np.random.seed(123)
    expected_next = np.random.RandomState(123).randn()
    for seed in (7, 7, 8):
        assert run(tmp_path, seed=seed).success
    first, second, other = (call["noise"] for call in engine.calls)
    assert first == second != other
    assert np.random.randn() == expected_next


def test_result_carries_license_terms(engine, tmp_path):
    data = run(tmp_path).data
    assert data["license"]["model"] == "BigScience Open RAIL-M"
    assert "machine generated" in data["license"]["disclosure_required"]


@pytest.mark.parametrize("bad", [{"voice": "nope"}, {"output_path": "out.ogg"}])
def test_invalid_inputs_fail_before_loading(engine, tmp_path, bad):
    assert not run(tmp_path, **bad).success
    assert engine.calls == []


def test_selector_routes_by_exact_tool(engine, tmp_path):
    result = TTSSelector().execute(
        {
            "preferred_tool": "supertonic_tts",
            "text": "안녕하세요.",
            "output_path": str(tmp_path / "out.wav"),
        }
    )
    assert result.success, result.error
    assert result.data["selected_tool"] == "supertonic_tts"
