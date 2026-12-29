---
name: supertonic-tts
description: Generate free, offline narration with Supertonic 3 (tool supertonic_tts), especially Korean narration for monetized videos. Use when the user wants Korean voiceover without a paid API, or a local voice whose license allows commercial use.
---

# Supertonic 3 TTS

Local CPU synthesis through ONNX Runtime. Install with `pip install supertonic`; no API key.
The first run downloads about 400 MB to `~/.cache/supertonic3`.

## License: tell the user before publishing

- Code: MIT. Model and built-in voices: [BigScience Open RAIL-M](https://huggingface.co/Supertone/supertonic-3/blob/main/LICENSE).
- Commercial use is allowed and no rights are claimed in the output.
- **Disclosure is required** (Attachment A (e)): state that the narration is machine generated wherever the video is published. Korean example: `이 영상의 내레이션은 AI 음성으로 제작했습니다.`
- Do not use it for impersonation without consent, medical advice, or the other Attachment A uses.

## Calling it

Route through `tts_selector` with `preferred_tool: "supertonic_tts"`. Unlike `preferred_provider`,
`preferred_tool` never falls back, so a voice with a different license cannot slip in.

| Input | Notes |
|---|---|
| `voice` | `F1`-`F5` female, `M1`-`M5` male. Default `F5`. |
| `language_code` | `ko`, `en`, `ja`, ... Detected as `ko` when the text contains Hangul. Set it for other languages. |
| `speed` | 0.7-2.0, default 1.0. |
| `seed` | Same text, voice and seed give the same audio. Change it to retake a bad line. |
| `output_path` | `.wav`, `.mp3` or `.flac`. |

## Checking Korean pronunciation

Transcribe the sample and compare it with the script before batch narration.

- ㅐ and ㅔ sound the same in modern Korean, so `재헌절` for `제헌절` is a transcript spelling difference, not a mispronunciation.
- A changed consonant or vowel, such as `재현절` or `재원절`, is a real slip. In tests with `제헌절`, `F1`, `F2`, `M1`, `M4` and `M5` each slipped at least once; `F5` was clean in all 15 uses.
- Weak spot: `답니다` was sometimes transcribed as `닫니다`. Listen to short verbs like this one.
- To fix a slip, change `seed`, then the voice, then the wording.
