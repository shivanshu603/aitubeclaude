"""Config and Topics loader/saver"""
import json, logging, threading
from pathlib import Path
from datetime import datetime

log = logging.getLogger(__name__)

CONFIG_FILE = "config/config.json"
TOPICS_FILE = "data/topics.json"
_lock = threading.Lock()


def load_config() -> dict:
    with open(CONFIG_FILE) as f:
        return json.load(f)


def load_topics() -> dict:
    try:
        with open(TOPICS_FILE) as f:
            return json.load(f)
    except Exception:
        return {"forced_queue": [], "used_topics": [], "used_titles": [], "stats": {"total_generated": 0, "last_generated_at": None}}


def save_topics(data: dict):
    with _lock:
        with open(TOPICS_FILE, "w") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)


def get_used_topics() -> list:
    return [t for t in load_topics().get("used_topics", []) if not t.startswith("_")]


def get_used_titles() -> list:
    return [t for t in load_topics().get("used_titles", []) if not t.startswith("_")]


def pop_forced_topic() -> str | None:
    """Get and remove first item from forced_queue if any"""
    with _lock:
        data = load_topics()
        queue = [t for t in data.get("forced_queue", []) if not t.startswith("_")]
        if queue:
            topic = queue.pop(0)
            data["forced_queue"] = queue
            save_topics(data)
            return topic
    return None


def mark_topic_used(topic: str, title: str):
    with _lock:
        data = load_topics()
        used = data.get("used_topics", [])
        if topic not in used:
            used.append(topic)
        data["used_topics"] = used[-500:]  # keep last 500

        titles = data.get("used_titles", [])
        if title not in titles:
            titles.append(title)
        data["used_titles"] = titles[-500:]

        stats = data.get("stats", {})
        stats["total_generated"] = stats.get("total_generated", 0) + 1
        stats["last_generated_at"] = datetime.now().isoformat()
        data["stats"] = stats

        save_topics(data)


def get_blacklist() -> list:
    cfg = load_config()
    return cfg.get("content", {}).get("blacklisted_topics", [])
