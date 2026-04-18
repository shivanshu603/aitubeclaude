"""
YouTube Uploader - Uses OAuth refresh token directly
No browser needed, works fully headless in GitHub Actions
Secrets needed: YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, YOUTUBE_REFRESH_TOKEN
"""
import os, json, logging, requests
from pathlib import Path
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from config_loader import load_config

log = logging.getLogger(__name__)
SCOPES     = ["https://www.googleapis.com/auth/youtube.upload"]
TOKEN_URI  = "https://oauth2.googleapis.com/token"


def _build_service():
    cid     = os.environ["YOUTUBE_CLIENT_ID"]
    csecret = os.environ["YOUTUBE_CLIENT_SECRET"]
    refresh = os.environ["YOUTUBE_REFRESH_TOKEN"]

    creds = Credentials(
        token=None,
        refresh_token=refresh,
        token_uri=TOKEN_URI,
        client_id=cid,
        client_secret=csecret,
        scopes=SCOPES,
    )
    # This auto-refreshes the access token
    creds.refresh(Request())
    log.info("YouTube credentials refreshed ✓")
    return build("youtube", "v3", credentials=creds)


class YouTubeUploader:
    def __init__(self):
        self._svc = None

    def _svc_build(self):
        if not self._svc:
            self._svc = _build_service()

    def upload(self, video_path: str, title: str, description: str,
               tags: list = None) -> str:
        self._svc_build()
        cfg     = load_config()
        privacy = cfg["channel"].get("youtube_privacy", "public")

        body = {
            "snippet": {
                "title":       title[:100],
                "description": description[:5000],
                "tags":        (tags or [])[:30],
                "categoryId":  "22",
            },
            "status": {
                "privacyStatus":            privacy,
                "selfDeclaredMadeForKids":  False,
                "madeForKids":              False,
            }
        }

        media = MediaFileUpload(
            video_path, mimetype="video/mp4",
            resumable=True, chunksize=5*1024*1024
        )
        req = self._svc.videos().insert(
            part=",".join(body.keys()), body=body, media_body=media
        )

        video_id = None
        while video_id is None:
            status, resp = req.next_chunk()
            if status:
                log.info(f"  Upload: {int(status.progress()*100)}%")
            if resp:
                video_id = resp["id"]

        url = f"https://youtube.com/shorts/{video_id}"
        log.info(f"✅ Uploaded → {url}")
        return video_id, url
