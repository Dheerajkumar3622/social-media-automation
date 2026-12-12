"""One-time helper to generate a YouTube OAuth Refresh Token from client_secret.json."""

import json
import os
from pathlib import Path
from dotenv import load_dotenv
from google_auth_oauthlib.flow import InstalledAppFlow

load_dotenv()

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]


def get_client_config() -> dict:
    """Load OAuth client config from client_secret.json or environment variables."""
    secret_path = Path("client_secret.json")
    if secret_path.exists():
        return json.loads(secret_path.read_text(encoding="utf-8"))

    client_id = os.environ.get("YT_CLIENT_ID", "").strip()
    client_secret = os.environ.get("YT_CLIENT_SECRET", "").strip()
    if not client_id or not client_secret:
        raise FileNotFoundError(
            "Provide client_secret.json or set YT_CLIENT_ID and YT_CLIENT_SECRET."
        )
    return {
        "installed": {
            "client_id": client_id,
            "client_secret": client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": ["http://localhost"],
        }
    }


def main() -> None:
    config = get_client_config()
    flow = InstalledAppFlow.from_client_config(config, scopes=SCOPES)
    creds = flow.run_local_server(
        port=8085,
        access_type="offline",
        prompt="consent",
        open_browser=True,
    )
    print("\n=== YOUTUBE OAUTH SUCCESS ===")
    print(f"YT_REFRESH_TOKEN={creds.refresh_token}")
    print("\nAdd YT_CLIENT_ID, YT_CLIENT_SECRET, and YT_REFRESH_TOKEN to .env and GitHub Secrets.")


if __name__ == "__main__":
    main()
