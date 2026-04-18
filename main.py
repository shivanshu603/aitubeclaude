"""
AITube Agent - Entry Point
No web server needed. Pure automation.
"""
import os, sys, logging
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "app"))

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("logs/agent.log", mode="a"),
    ],
)
log = logging.getLogger(__name__)


def check_env():
    required = [
        "GEMINI_API_KEY",
        "YOUTUBE_CLIENT_ID",
        "YOUTUBE_CLIENT_SECRET",
        "YOUTUBE_REFRESH_TOKEN",
    ]
    missing = [k for k in required if not os.getenv(k)]
    if missing:
        log.error("=" * 55)
        log.error(f"❌ MISSING GITHUB SECRETS: {missing}")
        log.error("Go to: Repo → Settings → Secrets → Actions")
        log.error("=" * 55)
        sys.exit(1)

    optional = ["PEXELS_API_KEY"]
    for k in optional:
        if not os.getenv(k):
            log.warning(f"⚠  Optional secret not set: {k} (Pexels clips disabled)")

    log.info("✅ All required secrets present")


def make_dirs():
    for d in ["logs", "data", "config", "assets/music",
              "temp/images", "temp/audio", "temp/video", "temp/clips"]:
        Path(d).mkdir(parents=True, exist_ok=True)


def main():
    log.info("=" * 55)
    log.info("   🤖 AITube Agent  —  Starting")
    log.info("=" * 55)

    make_dirs()
    check_env()

    from agent import AITubeAgent
    agent = AITubeAgent()

    mode = os.getenv("AGENT_MODE", "continuous")
    log.info(f"Mode: {mode}")

    if mode == "continuous":
        t = agent.start_loop()
        t.join()   # Block until loop finishes (hits max_videos or stop)

    elif mode == "once":
        story = os.getenv("CUSTOM_STORY") or None
        agent.run_pipeline(forced_topic=story)

    log.info("✅ AITube Agent finished.")


if __name__ == "__main__":
    main()
