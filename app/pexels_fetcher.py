"""
Pexels Video Fetcher
Downloads matching stock footage clips to blend with AI images
"""
import os, logging, requests, time
from pathlib import Path

log = logging.getLogger(__name__)
PEXELS_BASE = "https://api.pexels.com/videos/search"


class PexelsFetcher:
    def __init__(self):
        self.key  = os.getenv("PEXELS_API_KEY", "")
        self.out  = Path("temp/clips")
        self.out.mkdir(parents=True, exist_ok=True)
        self.sess = requests.Session()
        if self.key:
            self.sess.headers["Authorization"] = self.key

    def enabled(self) -> bool:
        return bool(self.key)

    def fetch_for_scenes(self, scenes: list, job_id: str) -> dict:
        """Returns {scene_n: local_clip_path} for scenes that got a clip"""
        if not self.enabled():
            log.info("PEXELS_API_KEY not set — skipping stock footage")
            return {}

        result = {}
        for scene in scenes:
            term = scene.get("pexels_search", "").strip()
            if not term:
                continue
            path = self._fetch_one(term, scene["n"], job_id)
            if path:
                result[scene["n"]] = path
            time.sleep(0.5)
        return result

    def _fetch_one(self, query: str, scene_n: int, job_id: str) -> str | None:
        try:
            r = self.sess.get(PEXELS_BASE, params={
                "query": query, "per_page": 5,
                "orientation": "portrait", "size": "medium"
            }, timeout=15)
            if r.status_code != 200:
                return None

            videos = r.json().get("videos", [])
            if not videos:
                return None

            # Pick best quality portrait clip
            for vid in videos:
                files = sorted(
                    [f for f in vid.get("video_files", []) if f.get("height", 0) >= 720],
                    key=lambda x: x.get("height", 0)
                )
                if not files:
                    files = vid.get("video_files", [])
                if not files:
                    continue

                chosen = files[0]
                clip_url = chosen["link"]
                out_path = self.out / f"clip_{job_id}_{scene_n:02d}.mp4"

                dr = self.sess.get(clip_url, timeout=45, stream=True)
                if dr.status_code == 200:
                    with open(str(out_path), "wb") as f:
                        for chunk in dr.iter_content(8192):
                            f.write(chunk)
                    log.info(f"  Clip scene {scene_n}: '{query}' → {out_path.name}")
                    return str(out_path)

        except Exception as e:
            log.warning(f"  Pexels fetch failed for '{query}': {e}")
        return None

    def cleanup(self, job_id: str):
        for f in self.out.glob(f"clip_{job_id}_*"):
            try: f.unlink()
            except: pass
