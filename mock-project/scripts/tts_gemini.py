#!/usr/bin/env python3
"""Generate Vietnamese-English male voiceover via Gemini Flash TTS, or attach a custom recording."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import wave
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
VOICE_PROFILE_PATH = ROOT / "config" / "voice_profile.json"
PRONUNCIATION_PATH = ROOT / "config" / "pronunciation.json"


def load_env() -> None:
    try:
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env")
        load_dotenv(ROOT.parent / ".env")
    except ImportError:
        for env_path in (ROOT / ".env", ROOT.parent / ".env"):
            if env_path.exists():
                for line in env_path.read_text(encoding="utf-8").splitlines():
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def extract_tts_text(raw_content: str) -> str:
    match = re.search(r"<!--\s*TTS_START\s*-->(.*?)<!--\s*TTS_END\s*-->", raw_content, flags=re.S | re.I)
    text = match.group(1) if match else raw_content
    # Remove timing cues like [0–3s HOOK] or [20-42s THỰC CHIẾN]
    text = re.sub(r"\[[^\]]*\d+s[^\]]*\]\s*", "", text)
    # Remove markdown formatting markers if any
    text = re.sub(r"[*_`#]+", "", text)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return "\n\n".join(lines)


def apply_pronunciation(text: str, glossary_path: Path) -> str:
    if not glossary_path.exists():
        return text
    data = json.loads(glossary_path.read_text(encoding="utf-8"))
    replacements: dict[str, str] = data.get("case_sensitive", {})
    for term, spoken in replacements.items():
        text = re.sub(rf"\b{re.escape(term)}\b", spoken, text)
    return text


def save_audio_wav(audio_bytes: bytes, output_path: Path, sample_rate: int = 24000, channels: int = 1, sample_width: int = 2) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if audio_bytes[:4] == b"RIFF":
        output_path.write_bytes(audio_bytes)
        return
    with wave.open(str(output_path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sample_width)
        wf.setframerate(sample_rate)
        wf.writeframes(audio_bytes)


def get_wav_duration(wav_path: Path) -> float | None:
    try:
        with wave.open(str(wav_path), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            return frames / float(rate) if rate else None
    except Exception:
        return None


def attach_custom_voice(voice_file: Path, output_path: Path) -> None:
    if not voice_file.exists():
        print(f"[ERROR] Không tìm thấy file thu âm: {voice_file}", file=sys.stderr)
        sys.exit(1)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    # Preserve original extension if user passed mp3 and output wasn't forced
    target = output_path
    if voice_file.suffix.lower() != output_path.suffix.lower():
        print(
            f"[INFO] File gốc là '{voice_file.suffix}', lưu nguyên bản tại '{output_path.with_suffix(voice_file.suffix)}' "
            "(Giai đoạn 2 với FFmpeg sẽ tự chuẩn hóa WAV/loudnorm)."
        )
        target = output_path.with_suffix(voice_file.suffix)
    shutil.copy2(voice_file, target)
    print(f"[OK] Đã nạp giọng thu thật -> {target}")


def synthesize_gemini(
    transcript: str,
    output_path: Path,
    model: str,
    voice_name: str,
    style_prompt: str,
    profile: dict[str, Any],
) -> None:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "your_gemini_api_key_here":
        print(
            "[ERROR] Chưa có GEMINI_API_KEY.\n"
            "Hãy tạo file .env từ .env.example và dán API key miễn phí từ https://aistudio.google.com/apikey",
            file=sys.stderr,
        )
        sys.exit(1)

    try:
        from google import genai
        from google.genai import types
    except ImportError:
        print(
            "[ERROR] Thiếu thư viện 'google-genai'. Chạy: .\\.venv\\Scripts\\pip.exe install -r requirements.txt",
            file=sys.stderr,
        )
        sys.exit(1)

    client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})

    config = types.GenerateContentConfig(
        response_modalities=["AUDIO"],
        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_name)
            )
        ),
    )

    is_v38 = "3.8" in model
    if is_v38 and hasattr(types, "SpeechMetadata"):
        contents: Any = [
            types.Content(
                role="user",
                parts=[
                    types.Part(
                        text=transcript,
                        speech_metadata=types.SpeechMetadata(style=style_prompt),
                    )
                ],
            )
        ]
    elif is_v38:
        # Older SDK without SpeechMetadata: send clean verbatim text
        contents = transcript
    else:
        # Legacy 2.5 preview style cue inline
        contents = f"Read aloud in this style ({style_prompt}):\n\n{transcript}"

    print(f"[INFO] Đang gọi Gemini TTS | model={model} | voice={voice_name} ...")
    try:
        response = client.models.generate_content(model=model, contents=contents, config=config)
    except Exception as exc:
        msg = str(exc)
        print(f"[ERROR] Gọi Gemini TTS thất bại ({model}): {msg}", file=sys.stderr)
        if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
            print(
                "[TIP] Free Tier Gemini TTS giới hạn rất chặt (~3 RPM / 10 RPD). "
                "Đợi 1 phút hoặc thử --model gemini-3.8-flash-lite-tts.",
                file=sys.stderr,
            )
        elif "404" in msg or "not found" in msg.lower():
            print(
                "[TIP] Model không khả dụng với tài khoản/key hiện tại. "
                "Thử --model gemini-3.8-flash-lite-tts hoặc --model gemini-2.5-flash-preview-tts.",
                file=sys.stderr,
            )
        sys.exit(1)

    audio_bytes: bytes | None = None
    mime_type = "unknown"
    if response.candidates:
        for part in response.candidates[0].content.parts:
            if getattr(part, "inline_data", None) and part.inline_data.data:
                audio_bytes = part.inline_data.data
                mime_type = getattr(part.inline_data, "mime_type", "unknown")
                break

    if not audio_bytes:
        print("[ERROR] API không trả về dữ liệu audio trong response.", file=sys.stderr)
        sys.exit(1)

    save_audio_wav(
        audio_bytes,
        output_path,
        sample_rate=int(profile.get("sample_rate", 24000)),
        channels=int(profile.get("channels", 1)),
        sample_width=int(profile.get("sample_width", 2)),
    )
    dur = get_wav_duration(output_path)
    dur_str = f"{dur:.1f}s" if dur else "n/a"
    print(f"[OK] Đã tạo audio: {output_path} ({len(audio_bytes):,} bytes | mime={mime_type} | duration={dur_str})")


def main() -> None:
    load_env()
    profile = json.loads(VOICE_PROFILE_PATH.read_text(encoding="utf-8"))

    parser = argparse.ArgumentParser(description="Sinh giọng đọc nam Gemini Flash TTS hoặc nạp file giọng thu thật.")
    parser.add_argument("--input", type=Path, help="File script.md hoặc .txt cần đọc")
    parser.add_argument("--text", type=str, help="Hoặc truyền trực tiếp đoạn văn bản cần đọc")
    parser.add_argument("--voice-file", type=Path, help="Chế độ giọng thật: đường dẫn file .wav/.mp3 bạn tự thu")
    parser.add_argument("--output", type=Path, required=True, help="Đường dẫn file audio đầu ra (vd: audio.wav)")
    parser.add_argument("--model", type=str, default=profile["default_model"], help="Model Gemini TTS")
    parser.add_argument("--voice", type=str, default=profile["voice_name"], help="Tên giọng nam (Charon, Puck, Orus, Fenrir)")
    parser.add_argument("--style", type=str, default=profile["style_prompt"], help="Hướng dẫn tông giọng")
    parser.add_argument("--no-glossary", action="store_true", help="Tắt từ điển phát âm config/pronunciation.json")
    parser.add_argument("--dry-run", action="store_true", help="Chỉ kiểm tra văn bản sạch & ước lượng thời lượng, không gọi API")
    args = parser.parse_args()

    if args.voice_file:
        attach_custom_voice(args.voice_file, args.output)
        return

    if args.input:
        if not args.input.exists():
            print(f"[ERROR] Không tìm thấy file đầu vào: {args.input}", file=sys.stderr)
            sys.exit(1)
        raw_text = args.input.read_text(encoding="utf-8")
        transcript = extract_tts_text(raw_text)
    elif args.text:
        transcript = args.text.strip()
    else:
        print("[ERROR] Cần truyền --input, --text hoặc --voice-file.", file=sys.stderr)
        sys.exit(1)

    if not args.no_glossary:
        transcript = apply_pronunciation(transcript, PRONUNCIATION_PATH)

    word_count = len(transcript.split())
    # Tiếng Việt tính theo âm tiết (~3.5-3.8 âm tiết/giây ở nhịp nói tự nhiên cho video ngắn)
    est_sec = round(word_count / 3.6)

    if args.dry_run:
        print(f"=== DRY RUN | model={args.model} | voice={args.voice} ===")
        print(f"Số từ: {word_count} | Ước lượng thời lượng: ~{est_sec}s")
        print("--- Văn bản gửi TTS ---")
        print(transcript)
        return

    synthesize_gemini(transcript, args.output, args.model, args.voice, args.style, profile)


if __name__ == "__main__":
    main()
