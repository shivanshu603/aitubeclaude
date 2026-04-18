"""
Video Composer - MoviePy
1080x1920 vertical Shorts
Ken Burns zoom + crossfade + animated captions + BGM + Pexels clip blending
"""
import os, random, logging, numpy as np
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageEnhance
from pydub import AudioSegment
from moviepy.editor import (
    ImageClip, VideoFileClip, AudioFileClip,
    CompositeVideoClip, concatenate_videoclips, ColorClip
)
from config_loader import load_config

log  = logging.getLogger(__name__)
W, H = 1080, 1920
FPS  = 30

FONT_PATHS = [
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    "/usr/share/fonts/truetype/ubuntu/Ubuntu-B.ttf",
]

KEN_BURNS_MOVES = ["zoom_in", "zoom_out", "pan_right", "pan_left",
                   "zoom_in_tl", "zoom_in_br", "pan_up", "pan_down"]


def _load_font(size: int):
    for p in FONT_PATHS:
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            pass
    return ImageFont.load_default()


class VideoComposer:
    def __init__(self):
        self.out   = Path("temp/video")
        self.music = Path("assets/music")
        self.out.mkdir(parents=True, exist_ok=True)

    # ─── Public ──────────────────────────────────────────────────

    def compose(self, script: dict, image_paths: list, audio_paths: list,
                clip_map: dict, job_id: str) -> str:
        """Full composition → returns final video path"""
        cfg       = load_config()
        ratio     = cfg["visuals"].get("pexels_clip_ratio", 0.5)
        mv        = cfg["audio"]["music_volume"]
        fi        = cfg["audio"]["music_fade_in_sec"]
        fo        = cfg["audio"]["music_fade_out_sec"]
        scenes    = script["scenes"]
        out_path  = self.out / f"video_{job_id}.mp4"

        log.info(f"Composing {len(scenes)} scenes → {W}x{H} @{FPS}fps")

        # Per-scene duration = actual voice duration + 0.4s padding
        durations = []
        for i, ap in enumerate(audio_paths):
            try:
                d = len(AudioSegment.from_mp3(ap)) / 1000.0
                d = max(d + 0.4, scenes[i].get("duration", 7))
            except Exception:
                d = scenes[i].get("duration", 7)
            durations.append(d)

        total_dur = sum(durations)
        log.info(f"Total duration: {total_dur:.1f}s")

        # Build scene clips
        built = []
        for i, (scene, img_p, aud_p, dur) in enumerate(
            zip(scenes, image_paths, audio_paths, durations)
        ):
            pexels_clip = clip_map.get(scene["n"])
            use_pexels  = pexels_clip and random.random() < ratio

            clip = self._build_scene(
                scene=scene, img_path=img_p, audio_path=aud_p,
                duration=dur, idx=i, use_pexels=use_pexels,
                pexels_path=pexels_clip
            )
            built.append(clip)

        # Concat with crossfade
        final_video = self._concat(built, crossfade=0.45)

        # Mix music + voice
        mixed_audio = self._mix_audio(audio_paths, durations, mv, fi, fo, job_id)
        if mixed_audio:
            final_video = final_video.set_audio(mixed_audio)

        # Render
        log.info(f"Rendering → {out_path.name}")
        final_video.write_videofile(
            str(out_path), fps=FPS, codec="libx264",
            audio_codec="aac", preset="fast",
            threads=2, logger=None,
            temp_audiofile=f"temp/audio/tmp_{job_id}.m4a",
            remove_temp=True,
        )
        final_video.close()
        if mixed_audio:
            try: mixed_audio.close()
            except: pass

        self._cleanup(job_id)
        log.info(f"Video ready: {out_path}")
        return str(out_path)

    # ─── Scene Builder ────────────────────────────────────────────

    def _build_scene(self, scene, img_path, audio_path, duration,
                     idx, use_pexels, pexels_path):
        if use_pexels and pexels_path:
            base = self._pexels_clip(pexels_path, duration, idx)
        else:
            base = self._image_clip(img_path, duration, idx)

        # Caption overlay
        cap_overlay = self._caption_overlay(scene.get("caption",""), duration)
        layers = [base]
        if cap_overlay: layers.append(cap_overlay)

        clip = CompositeVideoClip(layers, size=(W,H)).set_duration(duration)

        # Voice audio
        try:
            a = AudioFileClip(audio_path).subclip(0, min(
                AudioFileClip(audio_path).duration, duration))
            clip = clip.set_audio(a)
        except Exception as e:
            log.warning(f"Scene {scene['n']} audio error: {e}")

        return clip

    def _image_clip(self, img_path: str, duration: float, idx: int) -> ImageClip:
        """Ken Burns animated image clip"""
        base_arr = self._load_image(img_path)
        move     = KEN_BURNS_MOVES[idx % len(KEN_BURNS_MOVES)]
        frames   = self._ken_burns(base_arr, duration, move)

        def make_frame(t):
            fi = min(int(t * FPS), len(frames)-1)
            return frames[fi]

        return ImageClip(make_frame, duration=duration, ismask=False)

    def _pexels_clip(self, clip_path: str, duration: float, idx: int):
        """Use Pexels video clip, resized to fit"""
        try:
            vc = VideoFileClip(clip_path, audio=False)
            # Loop if shorter than needed
            loops = []
            cur = 0
            while cur < duration:
                sub = vc.subclip(0, min(vc.duration, duration - cur))
                loops.append(sub)
                cur += sub.duration
            if len(loops) > 1:
                vc2 = concatenate_videoclips(loops)
            else:
                vc2 = loops[0]
            vc2 = vc2.subclip(0, duration)

            # Resize/crop to 1080x1920
            vw, vh = vc2.size
            scale  = max(W/vw, H/vh) * 1.05
            vc2    = vc2.resize(width=int(vw*scale), height=int(vh*scale))
            x_c    = (vc2.size[0] - W) // 2
            y_c    = (vc2.size[1] - H) // 2
            vc2    = vc2.crop(x1=x_c, y1=y_c, x2=x_c+W, y2=y_c+H)
            return vc2
        except Exception as e:
            log.warning(f"Pexels clip error: {e}, fallback to image")
            return ColorClip((W,H), color=(15,15,35), duration=duration)

    def _caption_overlay(self, text: str, duration: float):
        if not text: return None
        try:
            canvas = Image.new("RGBA", (W,H), (0,0,0,0))
            draw   = ImageDraw.Draw(canvas)
            fs     = 80
            font   = _load_font(fs)

            # Word wrap
            words = text.upper().split()
            lines, cur = [], ""
            for w in words:
                test = (cur+" "+w).strip()
                bb   = draw.textbbox((0,0), test, font=font)
                if bb[2]-bb[0] > W-100:
                    if cur: lines.append(cur)
                    cur = w
                else:
                    cur = test
            if cur: lines.append(cur)

            lh     = fs + 14
            total_h= len(lines)*lh
            y0     = H - total_h - 130

            for li, line in enumerate(lines):
                bb = draw.textbbox((0,0), line, font=font)
                lw = bb[2]-bb[0]
                x  = (W-lw)//2
                y  = y0 + li*lh
                # Shadow
                draw.text((x+4, y+4), line, font=font, fill=(0,0,0,180))
                # Outline
                for dx in [-2,0,2]:
                    for dy in [-2,0,2]:
                        if dx or dy:
                            draw.text((x+dx,y+dy), line, font=font, fill=(0,0,0,200))
                # White fill
                draw.text((x, y), line, font=font, fill=(255,255,255,255))

            # Golden underline accent
            ay = y0 + total_h + 6
            draw.rectangle([W//2-80, ay, W//2+80, ay+5], fill=(255,200,0,220))

            frame = np.array(canvas)
            oc = ImageClip(frame, ismask=False, duration=duration)
            return oc.crossfadein(0.2).crossfadeout(0.2)
        except Exception as e:
            log.warning(f"Caption overlay failed: {e}")
            return None

    # ─── Ken Burns ────────────────────────────────────────────────

    def _load_image(self, path: str) -> np.ndarray:
        img   = Image.open(path).convert("RGB")
        scale = max(W/img.width, H/img.height) * 1.18
        nw    = int(img.width*scale)
        nh    = int(img.height*scale)
        img   = img.resize((nw, nh), Image.LANCZOS)
        l = (nw-W)//2; t = (nh-H)//2
        img = img.crop((l,t,l+W,t+H))
        return np.array(img)

    def _ken_burns(self, arr: np.ndarray, duration: float, move: str) -> list:
        n  = max(int(duration*FPS), 1)
        h, w = arr.shape[:2]
        frames = []
        for i in range(n):
            t = i / max(n-1, 1)
            # Ease in-out
            t_ease = t*t*(3-2*t)

            if   move == "zoom_in":    s=1.0+0.12*t_ease; cx,cy=w//2,h//2
            elif move == "zoom_out":   s=1.12-0.12*t_ease; cx,cy=w//2,h//2
            elif move == "pan_right":  s=1.08; cx=int(w*0.44+w*0.12*t_ease); cy=h//2
            elif move == "pan_left":   s=1.08; cx=int(w*0.56-w*0.12*t_ease); cy=h//2
            elif move == "zoom_in_tl": s=1.0+0.10*t_ease; cx=int(w*0.38); cy=int(h*0.38)
            elif move == "zoom_in_br": s=1.0+0.10*t_ease; cx=int(w*0.62); cy=int(h*0.62)
            elif move == "pan_up":     s=1.08; cx=w//2; cy=int(h*0.56-h*0.12*t_ease)
            elif move == "pan_down":   s=1.08; cx=w//2; cy=int(h*0.44+h*0.12*t_ease)
            else:                      s=1.0; cx,cy=w//2,h//2

            cw = max(int(W/s), 2); ch = max(int(H/s), 2)
            x1 = max(0, min(cx-cw//2, w-cw))
            y1 = max(0, min(cy-ch//2, h-ch))
            crop  = arr[y1:y1+ch, x1:x1+cw]
            frame = np.array(Image.fromarray(crop).resize((W,H), Image.LANCZOS))
            frames.append(frame)
        return frames

    # ─── Concat ───────────────────────────────────────────────────

    def _concat(self, clips: list, crossfade: float = 0.45):
        if not clips: return ColorClip((W,H), color=(0,0,0), duration=1)
        if len(clips) == 1: return clips[0]
        result = clips[0]
        for c in clips[1:]:
            result = result.crossfadeout(crossfade)
            c      = c.crossfadein(crossfade)
            result = concatenate_videoclips([result,c], padding=-crossfade, method="compose")
        return result

    # ─── Audio Mix ────────────────────────────────────────────────

    def _mix_audio(self, voice_paths, durations, mv, fi, fo, job_id):
        music_files = (list(self.music.glob("*.mp3")) +
                       list(self.music.glob("*.wav")) +
                       list(self.music.glob("*.m4a")))
        if not music_files:
            log.info("No music files in assets/music/ — voice only")
            return None

        try:
            # Merge all voice segments
            combined = AudioSegment.empty()
            for vp, dur in zip(voice_paths, durations):
                seg = AudioSegment.from_mp3(vp)
                pad = max(int((dur - len(seg)/1000)*1000), 0)
                combined += seg + AudioSegment.silent(pad + 400)

            total_ms = len(combined)

            # Load random music, loop to length
            music = AudioSegment.from_file(str(random.choice(music_files)))
            while len(music) < total_ms + 4000:
                music = music + music
            music = music[:total_ms+4000]
            music = music.fade_in(fi*1000).fade_out(fo*1000)

            # Duck music
            db_adj = 20 * (np.log10(mv) if mv > 0 else -10)
            music  = music + db_adj

            # Overlay
            combined = combined[:total_ms]
            if len(combined) < total_ms:
                combined += AudioSegment.silent(total_ms - len(combined))

            final_mix = combined.overlay(music[:total_ms])
            out_path  = f"temp/audio/mix_{job_id}.wav"
            final_mix.export(out_path, format="wav")
            return AudioFileClip(out_path)

        except Exception as e:
            log.warning(f"Music mix failed: {e}")
            return None

    # ─── Cleanup ──────────────────────────────────────────────────

    def _cleanup(self, job_id: str):
        for folder in ["temp/images","temp/audio","temp/clips"]:
            for f in Path(folder).glob(f"*{job_id}*"):
                try: f.unlink()
                except: pass
