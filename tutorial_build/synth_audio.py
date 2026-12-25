"""Make narration audio and word timings, then build the scene timeline."""

from __future__ import annotations

import asyncio
import json
import re
import subprocess
import sys
import wave
from pathlib import Path

import edge_tts
import imageio_ffmpeg

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from tutorial_content import FPS, RATE, SCENES, VOICE  # noqa: E402

AUDIO = HERE / "audio"
AUDIO.mkdir(exist_ok=True)
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
SAMPLE_RATE = 24000


def norm(word: str) -> str:
    return re.sub(r"[^a-z0-9]", "", word.lower())


async def synth(text: str, mp3_path: Path) -> list[dict]:
    last_error: Exception | None = None
    for attempt in range(4):
        communicate = edge_tts.Communicate(text, voice=VOICE, rate=RATE, boundary="WordBoundary")
        audio = bytearray()
        words: list[dict] = []
        try:
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    audio.extend(chunk["data"])
                elif chunk["type"] == "WordBoundary":
                    words.append({
                        "t": round(chunk["offset"] / 1e7, 4),
                        "d": round(chunk["duration"] / 1e7, 4),
                        "text": chunk["text"],
                    })
            if not audio or not words:
                raise RuntimeError("Text to speech returned no audio or no word timings.")
            mp3_path.write_bytes(audio)
            return words
        except Exception as error:  # The speech service can drop a request; try again.
            last_error = error
            await asyncio.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Text to speech failed for {mp3_path.name}: {last_error}")


def decode_pcm(mp3_path: Path) -> bytes:
    result = subprocess.run(
        [FFMPEG, "-v", "error", "-i", str(mp3_path), "-f", "s16le", "-ac", "1", "-ar", str(SAMPLE_RATE), "-"],
        capture_output=True, check=True,
    )
    return result.stdout


def assign_word_times(text: str, words: list[dict]) -> list[dict]:
    """Match each written word to a spoken word boundary, in order."""
    written = [(token, norm(token)) for token in text.split()]
    cursor = 0
    timed: list[dict] = []
    for token, key in written:
        found = None
        for j in range(cursor, len(words)):
            spoken = norm(words[j]["text"])
            if not spoken or not key:
                cursor = j + 1
                continue
            if spoken == key:
                found = j
                break
            # Numbers or symbols can be spoken differently; accept a close prefix match.
            if (len(key) >= 4 and (spoken.startswith(key) or key.startswith(spoken))):
                found = j
                break
        if found is not None:
            cursor = found + 1
            timed.append({"token": token, "t": words[found]["t"], "d": words[found]["d"]})
        else:
            timed.append({"token": token, "t": None, "d": 0.0})
    return timed


def build_cues(text: str, words: list[dict], voice_duration: float, max_chars: int = 86) -> tuple[list[dict], list[dict]]:
    timed = assign_word_times(text, words)
    # Fill any unmatched words by interpolating between known neighbors.
    last_known = 0.0
    i = 0
    while i < len(timed):
        if timed[i]["t"] is None:
            j = i
            while j < len(timed) and timed[j]["t"] is None:
                j += 1
            next_known = timed[j]["t"] if j < len(timed) else voice_duration
            span = max(0.05, next_known - last_known)
            count = j - i
            for k in range(i, j):
                timed[k]["t"] = round(last_known + span * (k - i + 1) / (count + 1), 4)
        last_known = timed[i]["t"]
        i += 1

    # Group the written words into subtitle-sized cues at natural breaks.
    sentences: list[list[dict]] = []
    current: list[dict] = []
    for word in timed:
        current.append(word)
        if re.search(r"[.!?]$", word["token"]):
            sentences.append(current)
            current = []
    if current:
        sentences.append(current)

    cues: list[dict] = []
    for sentence in sentences:
        chunk: list[dict] = []
        for word in sentence:
            candidate = " ".join([w["token"] for w in chunk] + [word["token"]])
            should_break = False
            if chunk:
                if len(candidate) > max_chars:
                    should_break = True
                elif re.search(r"[,;:]$", chunk[-1]["token"]) and len(" ".join(w["token"] for w in chunk)) >= 30:
                    should_break = True
            if should_break:
                cues.append(chunk)
                chunk = []
            chunk.append(word)
        if chunk:
            cues.append(chunk)

    result: list[dict] = []
    for index, chunk in enumerate(cues):
        start = max(0.0, chunk[0]["t"] - 0.06)
        if index + 1 < len(cues):
            end = max(start + 0.4, cues[index + 1][0]["t"] - 0.06)
        else:
            end = max(start + 0.5, voice_duration + 0.25)
        result.append({"text": " ".join(w["token"] for w in chunk), "start": round(start, 3), "end": round(end, 3)})
    return result, timed


def main() -> None:
    timeline: list[dict] = []
    gaps: list[bytes] = []
    full_pcm = bytearray()
    cursor = 0.0
    for index, scene in enumerate(SCENES, start=1):
        key = f"scene_{index:02d}"
        mp3 = AUDIO / f"{key}.mp3"
        words_json = AUDIO / f"{key}.json"
        if mp3.exists() and words_json.exists() and "--force" not in sys.argv:
            words = json.loads(words_json.read_text())
        else:
            words = asyncio.run(synth(scene["narration"], mp3))
            words_json.write_text(json.dumps(words, indent=1))
        pcm = decode_pcm(mp3)
        voice_duration = len(pcm) / 2 / SAMPLE_RATE
        cues, timed = build_cues(scene["narration"], words, voice_duration)
        lead_pcm = b"\x00\x00" * int(round(scene["lead"] * SAMPLE_RATE))
        tail_pcm = b"\x00\x00" * int(round(scene["tail"] * SAMPLE_RATE))
        scene_pcm = lead_pcm + pcm + tail_pcm
        scene_duration = len(scene_pcm) / 2 / SAMPLE_RATE
        for cue in cues:
            cue["start"] = round(scene["lead"] + cue["start"], 3)
            cue["end"] = round(min(scene_duration, scene["lead"] + cue["end"]), 3)
        timeline.append({
            "index": index,
            "id": scene["id"],
            "title": scene["title"],
            "lead": scene["lead"],
            "voice_duration": round(voice_duration, 3),
            "duration": round(scene_duration, 3),
            "start": round(cursor, 3),
            "end": round(cursor + scene_duration, 3),
            "cues": cues,
            "words": [{"token": w["token"], "t": round(scene["lead"] + w["t"], 3)} for w in timed],
            "unmatched": sum(1 for w in assign_word_times(scene["narration"], words) if w["t"] is None),
        })
        full_pcm.extend(scene_pcm)
        cursor += scene_duration

    wav_path = AUDIO / "narration.wav"
    with wave.open(str(wav_path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(SAMPLE_RATE)
        handle.writeframes(bytes(full_pcm))
    (HERE / "timeline.json").write_text(json.dumps({
        "fps": FPS, "sample_rate": SAMPLE_RATE, "total_duration": round(cursor, 3),
        "total_frames": int(round(cursor * FPS)), "scenes": timeline,
    }, indent=1))
    print(f"Total video duration: {cursor:.2f}s ({int(round(cursor * FPS))} frames at {FPS} fps)")
    for item in timeline:
        print(f"\n[{item['index']:02d}] {item['title']}  start={item['start']:.2f} dur={item['duration']:.2f} (voice {item['voice_duration']:.2f}) unmatched={item['unmatched']}")
        for ci, cue in enumerate(item["cues"]):
            print(f"   {ci}: {cue['start']:6.2f}-{cue['end']:6.2f} [{len(cue['text']):2d}] {cue['text']}")


if __name__ == "__main__":
    main()
