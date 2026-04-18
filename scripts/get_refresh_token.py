"""
get_refresh_token.py
Run this ONCE on your local machine to get your YouTube refresh token.
Then add it to GitHub Secrets as YOUTUBE_REFRESH_TOKEN.

Steps:
  1. pip install google-auth-oauthlib
  2. python scripts/get_refresh_token.py
  3. Browser opens → login → copy the refresh token printed
  4. Add to GitHub Secrets as YOUTUBE_REFRESH_TOKEN
"""
import os, sys, json, webbrowser
from pathlib import Path

try:
    from google_auth_oauthlib.flow import InstalledAppFlow
except ImportError:
    print("Installing google-auth-oauthlib...")
    os.system(f"{sys.executable} -m pip install google-auth-oauthlib")
    from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]

def main():
    print("\n" + "="*60)
    print("  YouTube Refresh Token Generator")
    print("  Run this ONCE → paste token into GitHub Secrets")
    print("="*60)

    cid = os.getenv("YOUTUBE_CLIENT_ID") or input("\nPaste your YouTube Client ID: ").strip()
    cs  = os.getenv("YOUTUBE_CLIENT_SECRET") or input("Paste your YouTube Client Secret: ").strip()

    client_config = {
        "installed": {
            "client_id":     cid,
            "client_secret": cs,
            "auth_uri":      "https://accounts.google.com/o/oauth2/auth",
            "token_uri":     "https://oauth2.googleapis.com/token",
            "redirect_uris": ["http://localhost:8080"],
        }
    }

    Path("config").mkdir(exist_ok=True)
    cfg_path = "config/_tmp_client.json"
    with open(cfg_path, "w") as f:
        json.dump(client_config, f)

    print("\n🌐 Opening browser — log in with your YouTube channel account...")
    print("   (If browser doesn't open, copy the URL shown in terminal)\n")

    flow = InstalledAppFlow.from_client_secrets_file(cfg_path, SCOPES)
    creds = flow.run_local_server(port=8080, open_browser=True)

    Path(cfg_path).unlink(missing_ok=True)

    refresh_token = creds.refresh_token

    print("\n" + "="*60)
    print("✅  SUCCESS!")
    print("="*60)
    print(f"\n📋  Your YOUTUBE_REFRESH_TOKEN:\n")
    print(f"    {refresh_token}")
    print(f"\n📋  Your YOUTUBE_CLIENT_ID:\n")
    print(f"    {creds.client_id}")
    print(f"\n📋  Your YOUTUBE_CLIENT_SECRET:\n")
    print(f"    {creds.client_secret}")

    print("\n" + "="*60)
    print("  NEXT STEPS:")
    print("="*60)
    print("  Go to your GitHub repo:")
    print("  Settings → Secrets and variables → Actions")
    print()
    print("  Add these 3 secrets:")
    print(f"  YOUTUBE_CLIENT_ID     = {creds.client_id}")
    print(f"  YOUTUBE_CLIENT_SECRET = {creds.client_secret}")
    print(f"  YOUTUBE_REFRESH_TOKEN = {refresh_token}")
    print()
    print("  You NEVER need to run this again.")
    print("  The agent will auto-refresh the token every time.")
    print("="*60 + "\n")

if __name__ == "__main__":
    main()
