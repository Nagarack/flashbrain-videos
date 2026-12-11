"""Upload a 1-second private test video with each refresh token and print which channel it landed on."""
import os
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

for name in ("YT_REFRESH_TOKEN_FR", "YT_REFRESH_TOKEN_EN"):
    creds = Credentials(None, refresh_token=os.environ[name], client_id=os.environ["YT_CLIENT_ID"],
                        client_secret=os.environ["YT_CLIENT_SECRET"], token_uri="https://oauth2.googleapis.com/token",
                        scopes=["https://www.googleapis.com/auth/youtube.upload"])
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    r = yt.videos().insert(part="snippet,status",
        body={"snippet": {"title": f"TEST {name} - a supprimer", "categoryId": "22"},
              "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False}},
        media_body=MediaFileUpload("scripts/test.mp4")).execute()
    print(f"{name} -> channel '{r['snippet'].get('channelTitle')}' ({r['snippet']['channelId']}), test video https://youtu.be/{r['id']}")
