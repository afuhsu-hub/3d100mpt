"""
100MPT 離線靜態語音導覽批次生成腳本
使用 Google Gemini TTS API 離線將 100 座《山的故事》轉成 audio/100MPT-001.mp3 ~ 100MPT-100.mp3。
支援斷點續傳（自動跳過已存在的 MP3）、指定單座山或範圍批次生成，並透過 ffmpeg 自動轉為輕量 MP3。

使用前請先安裝套件並設定環境變數：
  pip install google-genai
  export GEMINI_API_KEY="你的_Gemini_API_Key"

執行範例：
  python scripts/generate_audio_guide.py                  # 生成全部尚未產生的 100 座導覽音檔
  python scripts/generate_audio_guide.py --limit 10       # 先生成前 10 座測試
  python scripts/generate_audio_guide.py --only 100MPT-001 100MPT-010
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import wave
from pathlib import Path

try:
    from google import genai
    from google.genai import types
except ImportError:
    genai = None
    types = None


DEFAULT_MODEL = "gemini-2.5-flash-preview-tts"
DEFAULT_VOICE = "Aoede"  # 溫潤自然的紀錄片旁白聲線；亦可改為 Kore / Charon / Zephyr
STYLE_INSTRUCTION = (
    "請以溫潤、沉穩、富有畫面感的台灣國語紀錄片旁白語氣朗讀，"
    "語速適中、咬字清晰，在段落轉換處自然停頓：\n\n"
)


def save_pcm_as_wav(pcm_bytes: bytes, wav_path: Path, sample_rate: int = 24000) -> None:
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)  # 16-bit PCM
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)


def convert_wav_to_mp3(wav_path: Path, mp3_path: Path, bitrate: str = "96k") -> bool:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return False
    cmd = [
        ffmpeg_bin,
        "-y",
        "-i",
        str(wav_path),
        "-codec:a",
        "libmp3lame",
        "-b:a",
        bitrate,
        str(mp3_path),
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return proc.returncode == 0


def build_narration_text(peak: dict) -> str:
    num = peak["peak_id"].split("-")[-1]
    intro = f"歡迎收聽臺灣小百岳語音導覽，編號 {num}，{peak['name']}。"
    story = (peak.get("story") or "").strip()
    return f"{intro}\n{story}"


def synthesize_peak(
    client,
    peak: dict,
    audio_dir: Path,
    model: str,
    voice: str,
    keep_wav: bool = False,
) -> Path:
    peak_id = peak["peak_id"]
    mp3_path = audio_dir / f"{peak_id}.mp3"
    wav_path = audio_dir / f"{peak_id}.wav"

    prompt = STYLE_INSTRUCTION + build_narration_text(peak)
    response = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(
                        voice_name=voice
                    )
                )
            ),
        ),
    )

    part = response.candidates[0].content.parts[0]
    audio_bytes = part.inline_data.data
    save_pcm_as_wav(audio_bytes, wav_path)

    if convert_wav_to_mp3(wav_path, mp3_path):
        if not keep_wav and wav_path.exists():
            wav_path.unlink()
        return mp3_path
    return wav_path


def main() -> None:
    parser = argparse.ArgumentParser(description="100MPT 離線語音導覽批次生成工具")
    parser.add_argument("--data", default="data/peaks.json", help="peaks.json 路徑")
    parser.add_argument("--out", default="audio", help="輸出音檔資料夾")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Gemini TTS 模型名稱")
    parser.add_argument("--voice", default=DEFAULT_VOICE, help="預置語音角色 (Aoede/Kore/Charon/Zephyr)")
    parser.add_argument("--only", nargs="*", help="僅生成指定的 peak_id，例如 100MPT-001 100MPT-010")
    parser.add_argument("--start", type=int, default=1, help="從第幾座開始 (1-100)")
    parser.add_argument("--limit", type=int, default=100, help="本次最多生成幾座")
    parser.add_argument("--delay", type=float, default=1.5, help="每次 API 呼叫間隔秒數")
    parser.add_argument("--force", action="store_true", help="強制覆寫已存在的音檔")
    parser.add_argument("--keep-wav", action="store_true", help="轉成 MP3 後保留原始 WAV")
    args = parser.parse_args()

    if genai is None:
        print("❌ 請先安裝 Google GenAI SDK：pip install google-genai", file=sys.stderr)
        sys.exit(1)

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("❌ 請先設定環境變數 GEMINI_API_KEY，例如：export GEMINI_API_KEY=\"你的金鑰\"", file=sys.stderr)
        sys.exit(1)

    with open(args.data, "r", encoding="utf-8") as f:
        peaks = json.load(f)

    audio_dir = Path(args.out)
    audio_dir.mkdir(parents=True, exist_ok=True)

    if args.only:
        targets = [p for p in peaks if p["peak_id"] in set(args.only)]
    else:
        targets = peaks[max(0, args.start - 1) : max(0, args.start - 1) + args.limit]

    client = genai.Client(api_key=api_key)
    has_ffmpeg = shutil.which("ffmpeg") is not None
    if not has_ffmpeg:
        print("⚠️ 未偵測到 ffmpeg，將直接輸出 .wav 檔（建議安裝 ffmpeg 以轉為輕量 .mp3）。")

    generated, skipped, failed = 0, 0, 0
    for idx, peak in enumerate(targets, 1):
        pid = peak["peak_id"]
        mp3_path = audio_dir / f"{pid}.mp3"
        wav_path = audio_dir / f"{pid}.wav"
        if not args.force and (mp3_path.exists() or (not has_ffmpeg and wav_path.exists())):
            print(f"[{idx}/{len(targets)}] 跳過 {pid} {peak['name']}（音檔已存在）")
            skipped += 1
            continue

        print(f"[{idx}/{len(targets)}] 正在生成 {pid} {peak['name']}...", end=" ", flush=True)
        for attempt in range(1, 4):
            try:
                out_file = synthesize_peak(
                    client, peak, audio_dir, args.model, args.voice, keep_wav=args.keep_wav
                )
                size_kb = out_file.stat().st_size / 1024
                print(f"✅ 完成 -> {out_file.name} ({size_kb:.1f} KB)")
                generated += 1
                break
            except Exception as exc:
                if attempt < 3:
                    wait_s = attempt * 4
                    print(f"\n   ⚠️ 第 {attempt} 次失敗 ({exc})，{wait_s} 秒後重試...", end=" ", flush=True)
                    time.sleep(wait_s)
                else:
                    print(f"❌ 失敗：{exc}")
                    failed += 1

        if idx < len(targets) and args.delay > 0:
            time.sleep(args.delay)

    print(f"\n批次任務結束：成功 {generated} 支、跳過 {skipped} 支、失敗 {failed} 支。")


if __name__ == "__main__":
    main()
