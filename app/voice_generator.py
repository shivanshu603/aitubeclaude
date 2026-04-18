"""
Voice Generator - edge-tts
Deep natural male voice, free, no API key needed
"""
import asyncio, logging
from pathlib import Path
from pydub import AudioSegment
from pydub.effects import normalize, compress_dynamic_range
import edge_tts
from config_loader import load_config

log = logging.getLogger(__name__)

# Best deep male voices ranked
DEEP_MALE_VOICES = {
    "en-US-GuyNeural":   "US Male - Guy (confident, authoritative)",
    "en-US-DavisNeural": "US Male - Davis (deep, dramatic)",
    "en-US-TonyNeural":  "US Male - Tony (strong, clear)",
    "en-GB-RyanNeural":  "British Male - Ryan (deep, elegant)",
    "en-US-ChristopherNeural": "US Male - Christopher (mature, deep)",
    "hi-IN-MadhurNeural": "Hindi Male - Madhur (authoritative)",
}


class VoiceGenerator:
    def __init__(self):
        self.out = Path("temp/audio")
        self.out.mkdir(parents=True, exist_ok=True)

    def generate_all(self, scenes: list, job_id: str) -> list:
        cfg   = load_config()
        voice = cfg["voice"]["model"]
        rate  = cfg["voice"]["rate"]
        pitch = cfg["voice"]["pitch"]

        log.info(f"Voice: {voice} | rate={rate} | pitch={pitch}")
        paths = []
        for scene in scenes:
            p = self._gen_scene(
                text=scene["narration"],
                scene_n=scene["n"],
                job_id=job_id,
                voice=voice,
                rate=rate,
                pitch=pitch,
            )
            paths.append(p)
        return paths

    def _gen_scene(self, text: str, scene_n: int, job_id: str,
                   voice: str, rate: str, pitch: str) -> str:
        out_path = self.out / f"voice_{job_id}_{scene_n:02d}.mp3"

        if not text.strip():
            AudioSegment.silent(2000).export(str(out_path), format="mp3")
            return str(out_path)

        # Synthesize
        asyncio.run(self._synthesize(text, voice, rate, pitch, str(out_path)))

        # Post-process: normalize + light compression for punchy voice
        audio = AudioSegment.from_mp3(str(out_path))
        audio = normalize(audio)
        audio = compress_dynamic_range(audio, threshold=-20.0, ratio=2.5,
                                       attack=5.0, release=50.0)
        # Slight bass boost feel via volume
        audio = audio + 1.5
        audio = audio.fade_in(30).fade_out(80)
        audio.export(str(out_path), format="mp3", bitrate="192k")

        dur = len(audio) / 1000
        log.info(f"  Voice scene {scene_n}: {dur:.1f}s")
        return str(out_path)

    async def _synthesize(self, text, voice, rate, pitch, path):
        comm = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
        await comm.save(path)

    @staticmethod
    def get_duration(path: str) -> float:
        return len(AudioSegment.from_mp3(path)) / 1000.0
