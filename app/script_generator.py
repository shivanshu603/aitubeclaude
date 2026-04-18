"""
Script Generator - Gemini
Generates scene-by-scene scripts, prevents topic repeats via topics.json
Auto-retries on 429 quota errors, falls back to cheaper models
"""
import os, json, logging, time, re
import google.generativeai as genai
from google.api_core.exceptions import ResourceExhausted, NotFound
from config_loader import load_config, get_used_topics, get_used_titles, get_blacklist

log = logging.getLogger(__name__)

GENRE_SYSTEM_PROMPTS = {
    "facts": """You create viral YouTube Shorts about mind-blowing, lesser-known facts that shock viewers.
Style: dramatic, surprising, builds curiosity. Hook in first 3 words. End with a shocking reveal.""",
    "health": """You create YouTube Shorts about health tips, medicinal foods, body secrets, and wellness.
Style: authoritative yet accessible. Real science-backed content. Transformation focus.""",
    "mythology": """You create YouTube Shorts about ancient mythology, gods, legends, epic stories.
Style: epic, dramatic, mysterious. Rich storytelling with vivid imagery.""",
    "horror": """You create YouTube Shorts about true horror, paranormal, dark mysteries, unsolved cases.
Style: suspenseful, spine-chilling, builds dread. Real events preferred.""",
    "space": """You create YouTube Shorts about space, cosmos, black holes, alien worlds, NASA discoveries.
Style: awe-inspiring, mind-expanding. Makes the viewer feel small yet fascinated.""",
    "history": """You create YouTube Shorts about forgotten history, ancient civilizations, lost empires, historical secrets.
Style: dramatic retelling, reveals hidden truths, connects past to present.""",
    "motivation": """You create YouTube Shorts about success mindset, overcoming failure, champion stories, mental strength.
Style: powerful, punchy, makes viewer want to take action immediately.""",
    "finance": """You create YouTube Shorts about money secrets, investment wisdom, wealth habits, financial freedom.
Style: practical, eye-opening, gives actionable tips.""",
    "nature": """You create YouTube Shorts about wildlife, ocean secrets, rainforest mysteries, animal superpowers.
Style: David Attenborough-esque. Vivid, detailed, makes nature feel magical.""",
    "spiritual": """You create YouTube Shorts about ancient wisdom, meditation, consciousness, inner power, divine secrets.
Style: calm yet profound. Makes viewer pause and reflect.""",
}

IMAGE_STYLE_PROMPTS = {
    "pixar_3d":   "Pixar/Disney 3D CGI render, expressive 3D animated characters, cinematic lighting, subsurface scattering, volumetric light, octane render quality",
    "cinematic":  "cinematic photography, 8K ultra HD, anamorphic lens, dramatic lighting, film grain, award-winning cinematography",
    "anime":      "detailed anime illustration, Studio Ghibli inspired, dramatic key lighting, vibrant colors, professional anime background art",
    "realistic":  "photorealistic, 8K ultra detailed, hyperrealistic, professional studio lighting, sharp focus, masterpiece quality",
    "watercolor": "professional watercolor painting, loose expressive brushwork, soft luminous colors, artistic masterpiece",
    "comic":      "dynamic comic book illustration, bold ink outlines, cel-shaded colors, Marvel/DC quality, dramatic composition",
}

# Models tried in order - lite has highest free quota
GEMINI_MODELS = [
    "gemini-2.0-flash-lite",
    "gemini-2.0-flash",
    "gemini-1.5-flash-latest",
    "gemini-1.5-flash-8b",
]


class ScriptGenerator:
    def __init__(self):
        genai.configure(api_key=os.environ["GEMINI_API_KEY"])
        self._model_idx = 0
        self.model = genai.GenerativeModel(GEMINI_MODELS[0])
        log.info(f"Gemini model: {GEMINI_MODELS[0]}")

    def _call_gemini(self, prompt: str) -> str:
        """Call Gemini with 429 retry + model fallback"""
        for attempt in range(10):
            try:
                resp = self.model.generate_content(prompt)
                return resp.text.strip()

            except ResourceExhausted as e:
                # Parse retry delay
                wait = 35
                m = re.search(r'retry in (\d+)', str(e))
                if m:
                    wait = int(m.group(1)) + 5
                log.warning(f"429 quota hit on {GEMINI_MODELS[self._model_idx]} "
                            f"(attempt {attempt+1}) — waiting {wait}s...")
                time.sleep(wait)

                # Every 2 retries, switch to next model
                if attempt > 0 and attempt % 2 == 0:
                    self._model_idx = (self._model_idx + 1) % len(GEMINI_MODELS)
                    log.info(f"Switching model → {GEMINI_MODELS[self._model_idx]}")
                    self.model = genai.GenerativeModel(GEMINI_MODELS[self._model_idx])

            except NotFound:
                self._model_idx = (self._model_idx + 1) % len(GEMINI_MODELS)
                log.warning(f"Model not found → trying {GEMINI_MODELS[self._model_idx]}")
                self.model = genai.GenerativeModel(GEMINI_MODELS[self._model_idx])

        raise RuntimeError("All Gemini models quota exhausted. Try again tomorrow.")

    def generate(self, forced_topic: str = None) -> dict:
        cfg          = load_config()
        genre        = cfg["content"]["genre"]
        language     = cfg["content"]["language"]
        n_scenes     = cfg["content"]["scenes_per_video"]
        duration     = cfg["content"]["video_duration_seconds"]
        custom_sys   = cfg["content"].get("custom_system_prompt", "")
        image_style  = cfg["visuals"]["image_style"]
        style_desc   = IMAGE_STYLE_PROMPTS.get(image_style, IMAGE_STYLE_PROMPTS["cinematic"])
        used_topics  = get_used_topics()[-100:]
        blacklist    = get_blacklist()
        system_p     = GENRE_SYSTEM_PROMPTS.get(genre, GENRE_SYSTEM_PROMPTS["facts"])

        lang_note    = ("Write ALL narration text in Hindi (Devanagari script)."
                        if language == "hi" else "Write ALL narration text in English.")
        forced_note  = f"\nTOPIC TO USE: {forced_topic}\n" if forced_topic else ""

        avoid_block = ""
        if used_topics:
            avoid_block = "\nAVOID these already-used topics (do NOT repeat them):\n" + \
                          "\n".join(f"- {t}" for t in used_topics[-30:])
        if blacklist:
            avoid_block += "\nNEVER use these blacklisted topics:\n" + \
                           "\n".join(f"- {t}" for t in blacklist)

        prompt = f"""{system_p}
{custom_sys}

Create a complete YouTube Shorts script.
{forced_note}
{lang_note}
Scenes: {n_scenes} | Total duration: ~{duration} seconds
Visual style for images: {style_desc}
{avoid_block}

STRICT RULES:
- Scene 1: Hook that stops scrolling (shocking stat, question, or claim)
- Build tension progressively
- Each narration: punchy 1-2 sentences max (will be spoken aloud)
- Image prompts: ultra-detailed, cinematic, no text/words in image
- End with memorable punchline + subscribe CTA

Return ONLY valid JSON (no markdown, no extra text):
{{
  "topic": "the core topic of this video (5-10 words)",
  "title": "YouTube Shorts title (max 60 chars, hooks viewer)",
  "description": "3 sentence YouTube description + 8 relevant hashtags",
  "tags": ["tag1","tag2","tag3","tag4","tag5","tag6","tag7","tag8"],
  "genre": "{genre}",
  "image_style": "{image_style}",
  "pexels_search_terms": ["term1","term2","term3"],
  "total_duration_seconds": {duration},
  "scenes": [
    {{
      "n": 1,
      "duration": 8,
      "narration": "Exact words to be spoken for this scene.",
      "image_prompt": "Ultra-detailed prompt. {style_desc}. Describe: subject, action, setting, lighting, mood, camera angle. Vertical 9:16 composition. No text.",
      "caption": "BOLD ON-SCREEN TEXT (max 5 words)",
      "pexels_search": "2-3 word search for stock footage matching this scene"
    }}
  ]
}}"""

        log.info(f"Generating script | genre={genre} | model={GEMINI_MODELS[self._model_idx]} | forced={bool(forced_topic)}")
        raw = self._call_gemini(prompt)

        # Clean markdown fences
        if "```" in raw:
            parts = raw.split("```")
            for p in parts:
                p = p.strip()
                if p.startswith("json"): p = p[4:].strip()
                if p.startswith("{"): raw = p; break

        data = json.loads(raw)
        log.info(f"Script ready: '{data['title']}' | {len(data['scenes'])} scenes | topic: {data['topic']}")
        return data
