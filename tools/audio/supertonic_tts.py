"""Supertonic 3 local text-to-speech provider tool.

Runs Supertone's open-weight Supertonic 3 model on CPU through ONNX Runtime.
Added primarily for Korean narration that may be used commercially: the code is
MIT and the weights are BigScience Open RAIL-M (see LICENSE_INFO for the terms
that follow the audio).
"""

from __future__ import annotations

import importlib.util
import threading
import time
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    RetryPolicy,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolStatus,
    ToolTier,
)

MODEL = "supertonic-3"
VOICES = ("F1", "F2", "F3", "F4", "F5", "M1", "M2", "M3", "M4", "M5")
DEFAULT_VOICE = "F5"
AUDIO_SUFFIXES = (".wav", ".mp3", ".flac")

LICENSE_INFO = {
    "code": "MIT",
    "model": "BigScience Open RAIL-M",
    "model_license_url": "https://huggingface.co/Supertone/supertonic-3/blob/main/LICENSE",
    "commercial_use": True,
    # Open RAIL-M Attachment A (e).
    "disclosure_required": (
        "State that the narration is machine generated wherever it is published "
        "(for example in the video description)."
    ),
}

# The SDK draws its starting noise from numpy's global generator.
_SYNTHESIS_LOCK = threading.Lock()


@lru_cache(maxsize=1)
def _load_engine():
    from supertonic import TTS

    return TTS(model=MODEL, auto_download=True)


def _has_hangul(text: str) -> bool:
    return any("가" <= ch <= "힣" for ch in unicodedata.normalize("NFC", text))


class SupertonicTTS(BaseTool):
    name = "supertonic_tts"
    version = "0.1.0"
    tier = ToolTier.VOICE
    capability = "tts"
    provider = "supertonic"
    stability = ToolStability.EXPERIMENTAL
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.SEEDED
    runtime = ToolRuntime.LOCAL

    dependencies = ["python:supertonic"]
    install_instructions = (
        "Install Supertonic (no API key or account needed):\n"
        "  pip install supertonic\n"
        "The first run downloads about 400 MB of model files from Hugging Face to "
        "~/.cache/supertonic3; later runs are offline.\n"
        "If a firewall blocks the download from *.xethub.hf.co, set HF_HUB_DISABLE_XET=1."
    )
    agent_skills = ["supertonic-tts"]

    capabilities = [
        "text_to_speech",
        "voice_selection",
        "offline_generation",
        "multilingual",
    ]
    supports = {
        "voice_cloning": False,
        "multilingual": True,
        "offline": True,
        "native_audio": True,
        "seed": True,
    }
    best_for = [
        "free Korean narration for monetized videos",
        "offline multilingual narration without an API key",
    ]
    not_good_for = [
        "voice clone matching",
        "projects that cannot disclose machine-generated narration",
    ]

    input_schema = {
        "type": "object",
        "required": ["text"],
        "properties": {
            "text": {"type": "string", "minLength": 1},
            "voice": {
                "type": "string",
                "enum": list(VOICES),
                "default": DEFAULT_VOICE,
                "description": "Built-in voice: F1-F5 (female) or M1-M5 (male).",
            },
            "voice_id": {"type": "string", "description": "Alias for voice."},
            "language_code": {
                "type": "string",
                "description": (
                    "Language such as ko or ko-KR. Defaults to ko when the text "
                    "contains Hangul, otherwise to the model's language-agnostic mode."
                ),
            },
            "speed": {"type": "number", "minimum": 0.7, "maximum": 2.0, "default": 1.0},
            "speaking_rate": {"type": "number", "description": "Alias for speed."},
            "steps": {
                "type": "integer",
                "minimum": 1,
                "maximum": 100,
                "default": 8,
                "description": "Synthesis steps; more is slower.",
            },
            "sentence_silence": {
                "type": "number",
                "minimum": 0,
                "default": 0.3,
                "description": "Seconds of silence between the chunks long text is split into.",
            },
            "seed": {"type": "integer", "minimum": 0, "default": 0},
            "output_path": {
                "type": "string",
                "description": "Destination ending in .wav, .mp3 or .flac.",
            },
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=2, ram_mb=1500, vram_mb=0, disk_mb=400, network_required=False
    )
    retry_policy = RetryPolicy(max_retries=1, retryable_errors=[])
    idempotency_key_fields = [
        "text",
        "voice",
        "voice_id",
        "language_code",
        "speed",
        "speaking_rate",
        "steps",
        "sentence_silence",
        "seed",
    ]
    side_effects = [
        "writes audio file to output_path",
        "downloads model files on first use",
    ]
    user_visible_verification = [
        "Listen to generated audio for intelligibility",
        "Confirm the published video discloses machine-generated narration",
    ]

    def get_status(self) -> ToolStatus:
        # find_spec instead of the base class's import: onnxruntime is slow to load.
        if importlib.util.find_spec("supertonic"):
            return ToolStatus.AVAILABLE
        return ToolStatus.UNAVAILABLE

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        if self.get_status() != ToolStatus.AVAILABLE:
            return ToolResult(
                success=False,
                error="Supertonic TTS not available. " + self.install_instructions,
            )

        start = time.time()
        try:
            result = self._generate(inputs)
        except Exception as exc:
            return ToolResult(success=False, error=f"Supertonic TTS failed: {exc}")

        result.duration_seconds = round(time.time() - start, 2)
        return result

    def _generate(self, inputs: dict[str, Any]) -> ToolResult:
        import numpy as np

        text = inputs["text"]
        voice = inputs.get("voice") or inputs.get("voice_id") or DEFAULT_VOICE
        if voice not in VOICES:
            raise ValueError(f"Unknown voice {voice!r}. Choose one of: {', '.join(VOICES)}")

        output_path = Path(inputs.get("output_path") or "tts_output.wav")
        if output_path.suffix.lower() not in AUDIO_SUFFIXES:
            raise ValueError(f"output_path must end in one of: {', '.join(AUDIO_SUFFIXES)}")

        if inputs.get("language_code"):
            language = inputs["language_code"].replace("_", "-").split("-")[0].lower()
        else:
            language = "ko" if _has_hangul(text) else "na"
        speed = float(inputs.get("speed") or inputs.get("speaking_rate") or 1.0)
        seed = int(inputs.get("seed") or 0)

        with _SYNTHESIS_LOCK:
            engine = _load_engine()
            random_state = np.random.get_state()
            np.random.seed(seed)
            try:
                wav, duration = engine.synthesize(
                    text,
                    voice_style=engine.get_voice_style(voice),
                    lang=language,
                    speed=speed,
                    total_steps=int(inputs.get("steps") or 8),
                    silence_duration=float(inputs.get("sentence_silence", 0.3)),
                )
            finally:
                np.random.set_state(random_state)
            engine.save_audio(wav, str(output_path))

        return ToolResult(
            success=True,
            data={
                "provider": self.provider,
                "model": MODEL,
                "voice": voice,
                "language": language,
                "speed": speed,
                "text_length": len(text),
                "audio_duration_seconds": round(float(duration[0]), 2),
                "output": str(output_path),
                "format": output_path.suffix.lower().lstrip("."),
                "license": dict(LICENSE_INFO),
            },
            artifacts=[str(output_path)],
            seed=seed,
            model=MODEL,
        )
