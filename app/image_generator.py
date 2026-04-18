"""
Image Generator - Pollinations AI (FLUX model)
Free, no API key, generates 608x1080 vertical images
"""
import time, logging, requests
from pathlib import Path
from urllib.parse import quote
from PIL import Image, ImageEnhance, ImageFilter
import io, numpy as np

log = logging.getLogger(__name__)

STYLE_PREFIX = {
    "pixar_3d":   "Pixar 3D CGI animation, Disney Pixar render, expressive 3D cartoon, volumetric cinematic lighting, subsurface scattering, octane render, 3D masterpiece, ",
    "cinematic":  "cinematic photography, anamorphic 70mm film, dramatic lighting, 8K ultra HD, film grain, award winning, ",
    "anime":      "professional anime key art, Studio Ghibli quality, detailed anime illustration, dramatic lighting, ",
    "realistic":  "photorealistic, hyperrealistic photography, 8K ultra detailed, professional lighting, sharp focus, ",
    "watercolor": "professional watercolor illustration, expressive brushwork, luminous colors, artistic masterpiece, ",
    "comic":      "dynamic comic book art, bold ink lines, cel-shaded vivid colors, Marvel quality, ",
}
STYLE_SUFFIX = ", vertical 9:16 portrait composition, no text no watermark no letters, masterpiece quality"
NEGATIVE     = "text, words, letters, watermark, logo, blurry, deformed, ugly, low quality, nsfw, duplicate, bad anatomy"


class ImageGenerator:
    def __init__(self):
        self.out = Path("temp/images")
        self.out.mkdir(parents=True, exist_ok=True)
        self.sess = requests.Session()
        self.sess.headers["User-Agent"] = "AITubeAgent/2.0"

    def generate_all(self, scenes: list, style: str, job_id: str,
                     on_progress=None) -> list:
        paths = []
        total = len(scenes)
        for i, scene in enumerate(scenes):
            log.info(f"  Image {i+1}/{total}...")
            p = self._gen_one(scene, style, job_id, i)
            paths.append(p)
            if on_progress: on_progress(i+1, total)
            if i < total - 1:
                time.sleep(2)   # be respectful to free API
        return paths

    def _gen_one(self, scene: dict, style: str, job_id: str, idx: int) -> str:
        out_path = self.out / f"img_{job_id}_{idx:02d}.jpg"
        prefix   = STYLE_PREFIX.get(style, "")
        prompt   = f"{prefix}{scene['image_prompt']}{STYLE_SUFFIX}"

        for attempt in range(3):
            try:
                encoded = quote(prompt, safe="")
                url = (f"https://image.pollinations.ai/prompt/{encoded}"
                       f"?width=608&height=1080&seed={idx*17+42}"
                       f"&model=flux&nologo=true&enhance=true")
                r = self.sess.get(url, timeout=90)
                r.raise_for_status()
                if len(r.content) < 8000:
                    raise ValueError(f"Too small: {len(r.content)}B")

                # Load, enhance, save
                img = Image.open(io.BytesIO(r.content)).convert("RGB")
                img = img.resize((608, 1080), Image.LANCZOS)
                img = ImageEnhance.Contrast(img).enhance(1.08)
                img = ImageEnhance.Color(img).enhance(1.10)
                img = ImageEnhance.Sharpness(img).enhance(1.15)
                img.save(str(out_path), "JPEG", quality=92)
                log.info(f"    ✓ {out_path.name} ({len(r.content)//1024}KB)")
                return str(out_path)

            except Exception as e:
                log.warning(f"    Image attempt {attempt+1}/3 failed: {e}")
                if attempt < 2:
                    time.sleep(4 + attempt * 3)

        # Fallback gradient
        return self._fallback(out_path, idx)

    def _fallback(self, path: Path, idx: int) -> str:
        colors = [(15,15,35), (35,10,20), (10,30,20), (30,15,10)]
        c = colors[idx % len(colors)]
        arr = np.zeros((1080, 608, 3), dtype=np.uint8)
        for y in range(1080):
            t = y / 1080
            arr[y, :] = [int(c[0]*(1-t)+50*t),
                          int(c[1]*(1-t)+50*t),
                          int(c[2]*(1-t)+70*t)]
        Image.fromarray(arr).save(str(path), "JPEG", quality=85)
        log.warning(f"    Fallback image used for {path.name}")
        return str(path)
