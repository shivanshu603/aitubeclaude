"""
AITube Agent - Main Pipeline
Script → Images → Pexels Clips → Voice → Video → Upload
"""
import logging, time, threading, os
from datetime import datetime
from pathlib import Path

from script_generator  import ScriptGenerator
from image_generator   import ImageGenerator
from pexels_fetcher    import PexelsFetcher
from voice_generator   import VoiceGenerator
from video_composer    import VideoComposer
from youtube_uploader  import YouTubeUploader
from config_loader     import (load_config, pop_forced_topic,
                                mark_topic_used, load_topics)

log = logging.getLogger(__name__)


class AITubeAgent:
    def __init__(self):
        self.script  = ScriptGenerator()
        self.images  = ImageGenerator()
        self.pexels  = PexelsFetcher()
        self.voice   = VoiceGenerator()
        self.video   = VideoComposer()
        self.yt      = YouTubeUploader()
        self._stop   = threading.Event()
        self.running = False

    # ─── Single Pipeline Run ──────────────────────────────────────

    def run_pipeline(self, forced_topic: str = None) -> dict:
        job_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        cfg    = load_config()
        log.info(f"\n{'━'*55}")
        log.info(f"▶  Pipeline START  |  job={job_id}")
        log.info(f"{'━'*55}")

        try:
            # 1. Script
            log.info("① Generating script...")
            script = self.script.generate(forced_topic=forced_topic)
            topic  = script["topic"]
            title  = script["title"]
            log.info(f"  Title : {title}")
            log.info(f"  Topic : {topic}")
            log.info(f"  Scenes: {len(script['scenes'])}")

            # 2. Images
            log.info("② Generating AI images (Pollinations FLUX)...")
            img_paths = self.images.generate_all(
                scenes=script["scenes"],
                style=script["image_style"],
                job_id=job_id,
            )

            # 3. Pexels clips (optional)
            log.info("③ Fetching Pexels stock clips...")
            clip_map = self.pexels.fetch_for_scenes(script["scenes"], job_id)
            log.info(f"  Clips fetched: {len(clip_map)}/{len(script['scenes'])}")

            # 4. Voice
            log.info("④ Generating voice narration (edge-tts deep male)...")
            voice_paths = self.voice.generate_all(script["scenes"], job_id)

            # 5. Video
            log.info("⑤ Composing final video...")
            video_path = self.video.compose(
                script=script,
                image_paths=img_paths,
                audio_paths=voice_paths,
                clip_map=clip_map,
                job_id=job_id,
            )
            log.info(f"  Video: {Path(video_path).stat().st_size // (1024*1024)} MB")

            # 6. Upload
            youtube_url = None
            video_id    = None
            if cfg["channel"].get("upload_enabled", True):
                log.info("⑥ Uploading to YouTube...")
                video_id, youtube_url = self.yt.upload(
                    video_path=video_path,
                    title=script["title"],
                    description=script["description"],
                    tags=script.get("tags", []),
                )
            else:
                log.info("⑥ Upload disabled in config — video saved locally")

            # Mark topic used
            mark_topic_used(topic, title)

            result = {
                "job_id":      job_id,
                "topic":       topic,
                "title":       title,
                "genre":       script.get("genre"),
                "style":       script.get("image_style"),
                "video_path":  video_path,
                "youtube_url": youtube_url,
                "video_id":    video_id,
                "done_at":     datetime.now().isoformat(),
            }

            log.info(f"{'━'*55}")
            log.info(f"✅ DONE  |  {youtube_url or video_path}")
            log.info(f"{'━'*55}\n")

            # Remove video file to save disk space
            try: Path(video_path).unlink()
            except: pass

            return result

        except Exception as e:
            log.error(f"❌ Pipeline error: {e}", exc_info=True)
            raise

    # ─── Continuous Loop ──────────────────────────────────────────

    def start_loop(self):
        self._stop.clear()
        self.running = True
        log.info("🔄 Continuous agent loop started")

        def loop():
            cfg    = load_config()
            max_v  = cfg["automation"]["max_videos_per_run"]
            wait_m = cfg["automation"]["wait_between_videos_minutes"]
            count  = 0

            while not self._stop.is_set():
                if count >= max_v:
                    log.info(f"Max videos/run reached ({max_v}). Stopping.")
                    break

                try:
                    forced = pop_forced_topic()
                    if forced:
                        log.info(f"📌 Using forced topic: {forced}")
                    self.run_pipeline(forced_topic=forced)
                    count += 1
                    log.info(f"Videos this run: {count}/{max_v}")

                    # Wait between videos
                    log.info(f"⏳ Waiting {wait_m} min before next video...")
                    for _ in range(wait_m * 60):
                        if self._stop.is_set(): break
                        time.sleep(1)

                except Exception as e:
                    log.error(f"Loop error: {e}")
                    log.info("Retrying in 90s...")
                    time.sleep(90)

            self.running = False
            log.info("🛑 Agent loop finished")

        t = threading.Thread(target=loop, daemon=True)
        t.start()
        return t

    def stop_loop(self):
        self._stop.set()
        self.running = False
