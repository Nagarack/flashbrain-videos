"""Schedule pending videos from queue.json on YouTube (free, via the YouTube Data API).

Each channel gets one video per day: FR at its publish_time_paris, EN likewise,
starting the day after the latest video already scheduled on that channel.
"""
import json, os, sys, datetime, zoneinfo, urllib.request, tempfile
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

PARIS = zoneinfo.ZoneInfo("Europe/Paris")
TOKENS = {"178788": "YT_TOKEN_FRANCE", "178769": "YT_TOKEN_ENG"}  # Flash Brain France / Flash Brain Eng
EXPECTED = {"178788": "UCFR5DFcw3TIMfDZmzSiT0SQ", "178769": "UCT3b09G9e6LwUtKpzX_zSAQ"}
MAX_PER_RUN = int(os.environ.get("MAX_PER_RUN", "50"))

def client(account):
    creds = Credentials(None, refresh_token=os.environ[TOKENS[account]],
                        client_id=os.environ["YT_CLIENT_ID"], client_secret=os.environ["YT_CLIENT_SECRET"],
                        token_uri="https://oauth2.googleapis.com/token",
                        scopes=["https://www.googleapis.com/auth/youtube.upload"])
    return build("youtube", "v3", credentials=creds, cache_discovery=False)

def main():
    data = json.load(open("queue.json"))
    now = datetime.datetime.now(PARIS)
    # first free day: today if the morning run happens before noon (videos go out in the evening), else tomorrow
    tomorrow = now.date() if now.hour < 12 else now.date() + datetime.timedelta(days=1)
    last = {}
    for d in data["done"]:
        day = datetime.datetime.fromisoformat(d["publish_at"]).astimezone(PARIS).date()
        last[d["account"]] = max(last.get(d["account"], day), day)
    yt = {}; n = 0
    for item in data["queue"]:
        if item["status"] != "pending" or n >= MAX_PER_RUN:
            continue
        acc = item["account"]
        day = max(tomorrow, last.get(acc, tomorrow - datetime.timedelta(days=1)) + datetime.timedelta(days=1))
        hh, mm = map(int, item["publish_time_paris"].split(":"))
        when = datetime.datetime(day.year, day.month, day.day, hh, mm, tzinfo=PARIS)
        p = item["params"]
        path = os.path.join(tempfile.gettempdir(), "v.mp4")
        if os.path.exists(item["file"]):
            path = item["file"]
        else:
            urllib.request.urlretrieve(p["video_url"], path)
        body = {"snippet": {"title": p["title"], "description": p["description"], "tags": p["tags"], "categoryId": p["category_id"]},
                "status": {"privacyStatus": "private", "publishAt": when.isoformat(), "selfDeclaredMadeForKids": p["made_for_kids"]}}
        if acc not in yt: yt[acc] = client(acc)
        try:
            r = yt[acc].videos().insert(part="snippet,status", body=body, media_body=MediaFileUpload(path, resumable=True)).execute()
        except Exception as e:
            if "uploadLimitExceeded" in str(e) or "quotaExceeded" in str(e):
                print("Daily limit reached, will retry on the next run:", item["file"])
                break
            item["status"] = "error"; item["error"] = str(e)[:500]
            print("ERROR", item["file"], e, file=sys.stderr)
            break
        if r["snippet"]["channelId"] != EXPECTED[acc]:
            item["status"] = "error"; item["error"] = f"uploaded to wrong channel {r['snippet']['channelId']} (video {r['id']}); stopped"
            print("ERROR", item["error"], file=sys.stderr)
            break
        item.update(status="done", video_id=r["id"], publish_at=when.isoformat())
        last[acc] = day; n += 1
        print(f"Scheduled {item['file']} on {item['channel']} for {when.isoformat()} -> https://youtu.be/{r['id']}")
    data["done"] += [i for i in data["queue"] if i["status"] == "done"]
    data["queue"] = [i for i in data["queue"] if i["status"] != "done"]
    json.dump(data, open("queue.json", "w"), ensure_ascii=False, indent=1)
    print(f"{n} video(s) scheduled, {len(data['queue'])} left in queue")

if __name__ == "__main__":
    main()
