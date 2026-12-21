"""Credential-gated official publishing APIs. Never retry a public upload blindly."""
import json
import hashlib
import re
import time
from urllib.error import HTTPError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

YOUTUBE_ID = "UC2hh-hkZtiHuuoc1NPo6e2w"
FACEBOOK_ID = "61597978854009"
INSTAGRAM_USERNAME = "smartlivingstyleus"
VERSION = "v27.0"


def call(url, token=None, form=None, data=None, method=None, headers=None):
    headers = {"Accept": "application/json", **(headers or {})}
    if token:
        headers["Authorization"] = "Bearer " + token
    if form is not None:
        data = urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    try:
        with urlopen(Request(url, data=data, headers=headers, method=method), timeout=120) as response:
            body = response.read()
            return json.loads(body) if body else {}, dict(response.headers)
    except HTTPError as error:
        raise ValueError(f"Publishing provider rejected the request (HTTP {error.code}).") from None
    except OSError:
        raise ValueError("Publishing request could not be confirmed. Check the platform before retrying.") from None


def checked_host(url, host):
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != host or parsed.username or parsed.password:
        raise ValueError("Unexpected provider upload endpoint")
    return url


def meta_caption(plan):
    credits = [f"{asset.get('author', 'Creator')} — {asset['source']}" for asset in plan["assets"].values()]
    return plan["postCaption"] + "\n\nAI narration and/or visuals. Footage credits:\n" + "\n".join(dict.fromkeys(credits))


def youtube(video, plan, social, progress):
    refresh = social.data["tokens"].get("youtube", {}).get("refresh_token") or social.setting("YOUTUBE_REFRESH_TOKEN")
    if not refresh:
        raise ValueError("Connect the Smart Living Studio YouTube account with upload permission")
    credentials, _ = call("https://oauth2.googleapis.com/token", form={"client_id": social.setting("YOUTUBE_CLIENT_ID"),
        "client_secret": social.setting("YOUTUBE_CLIENT_SECRET"), "refresh_token": refresh, "grant_type": "refresh_token"})
    token = credentials["access_token"]
    channel, _ = call("https://www.googleapis.com/youtube/v3/channels?part=id&mine=true", token=token)
    if [x["id"] for x in channel.get("items", [])] != [YOUTUBE_ID]:
        raise ValueError("The authorized YouTube account is not Smart Living Studio")
    metadata = {"snippet": {"title": plan["title"][:100], "description": meta_caption(plan)[:5000], "categoryId": "26", "defaultLanguage": "en-US"},
                "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True}}
    _, headers = call("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status", token=token,
                      data=json.dumps(metadata).encode(), method="POST", headers={"Content-Type": "application/json", "X-Upload-Content-Length": str(video.stat().st_size), "X-Upload-Content-Type": "video/mp4"})
    location = next(v for k, v in headers.items() if k.lower() == "location")
    checked_host(location, "www.googleapis.com")
    progress("publishing", "YouTube upload session created for the verified brand channel.")
    uploaded, _ = call(location, token=token, data=video.read_bytes(), method="PUT", headers={"Content-Type": "video/mp4"})
    video_id = uploaded["id"]
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        raise ValueError("Unexpected YouTube video identifier")
    status = uploaded.get("status", {})
    return {"url": f"https://www.youtube.com/shorts/{video_id}", "externalId": video_id,
            "published": status.get("privacyStatus") == "public" and status.get("uploadStatus") == "processed"}


def facebook(video, plan, setting, progress):
    token = setting("STUDIO_FACEBOOK_PAGE_ACCESS_TOKEN")
    if not token:
        raise ValueError("A Smart Living Crafts Page access token with publishing permission is required")
    base = f"https://graph.facebook.com/{VERSION}"
    identity, _ = call(base + "/me?fields=id,name", token=token)
    if identity.get("id") != FACEBOOK_ID:
        raise ValueError("The Facebook token is not for Smart Living Crafts")
    started, _ = call(base + "/me/video_reels", token=token, form={"upload_phase": "start"})
    external_id = started["video_id"]
    target = checked_host(started["upload_url"], "rupload.facebook.com")
    progress("publishing", "Facebook Reel upload session created for the verified Page.")
    call(target, data=video.read_bytes(), method="POST", headers={"Authorization": "OAuth " + token, "offset": "0", "file_size": str(video.stat().st_size), "Content-Type": "application/octet-stream"})
    finished, _ = call(base + "/me/video_reels", token=token, form={"upload_phase": "finish", "video_id": external_id,
        "video_state": "PUBLISHED", "description": meta_caption(plan), "title": plan["title"], "is_ai_generated": "true"})
    if not finished.get("success"):
        raise ValueError("Facebook did not confirm the publish request")
    return {"url": f"https://www.facebook.com/reel/{external_id}/", "externalId": str(external_id), "published": False}


def instagram(video, plan, setting, progress, hosted_url):
    token, account = setting("STUDIO_INSTAGRAM_ACCESS_TOKEN"), setting("STUDIO_INSTAGRAM_ACCOUNT_ID")
    if not token or not account or not account.isdigit():
        raise ValueError("Configure the separate Smart Living Style Instagram publishing account")
    # Instagram Login uses a publicly reachable file. This URL is supplied only for
    # the already reviewed finished MP4, not for raw clips or private source data.
    if not hosted_url or urlparse(hosted_url).scheme != "https" or urlparse(hosted_url).hostname != "nifty50-event-agent.netlify.app":
        raise ValueError("Host the reviewed Instagram MP4 at a public Netlify URL, or publish manually")
    parsed = urlparse(hosted_url)
    if parsed.username or parsed.password or parsed.port not in (None, 443):
        raise ValueError("Invalid public video URL")
    expected = hashlib.sha256(video.read_bytes()).digest()
    actual = hashlib.sha256()
    count = 0
    with urlopen(hosted_url, timeout=60) as response:
        checked_host(response.geturl(), "nifty50-event-agent.netlify.app")
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            count += len(chunk)
            if count > video.stat().st_size:
                raise ValueError("Hosted MP4 differs from the approved file")
            actual.update(chunk)
    if actual.digest() != expected:
        raise ValueError("Hosted MP4 differs from the approved file")
    base = f"https://graph.instagram.com/{VERSION}"
    identity, _ = call(base + f"/{account}?fields=id,username", token=token)
    if identity.get("username") != INSTAGRAM_USERNAME:
        raise ValueError("The Instagram token is not for Smart Living Style")
    created, _ = call(base + f"/{account}/media", token=token, form={"media_type": "REELS", "video_url": hosted_url,
                      "caption": meta_caption(plan)[:2200], "share_to_feed": "true"})
    container = created["id"]
    progress("publishing", "Instagram media container created; waiting for video processing.")
    for attempt in range(15):
        status, _ = call(base + f"/{container}?fields=status_code", token=token)
        if status.get("status_code") == "FINISHED":
            break
        if status.get("status_code") in ("ERROR", "EXPIRED"):
            raise ValueError("Instagram could not process the hosted video")
        time.sleep(5)
    else:
        raise ValueError("Instagram processing has not completed. Review its container before retrying.")
    published, _ = call(base + f"/{account}/media_publish", token=token, form={"creation_id": container})
    external_id = published["id"]
    detail, _ = call(base + f"/{external_id}?fields=permalink", token=token)
    return {"url": detail.get("permalink"), "externalId": str(external_id), "published": bool(detail.get("permalink"))}


def check_published(platform, external_id, social, setting):
    if platform == "youtube":
        refresh = social.data["tokens"].get("youtube", {}).get("refresh_token") or social.setting("YOUTUBE_REFRESH_TOKEN")
        credentials, _ = call("https://oauth2.googleapis.com/token", form={"client_id": social.setting("YOUTUBE_CLIENT_ID"),
            "client_secret": social.setting("YOUTUBE_CLIENT_SECRET"), "refresh_token": refresh, "grant_type": "refresh_token"})
        data, _ = call("https://www.googleapis.com/youtube/v3/videos?" + urlencode({"part":"status", "id":external_id}), token=credentials["access_token"])
        status = next(iter(data.get("items", [])), {}).get("status", {})
        return status.get("privacyStatus") == "public" and status.get("uploadStatus") == "processed"
    if platform == "facebook":
        data, _ = call(f"https://graph.facebook.com/{VERSION}/{external_id}?fields=status", token=setting("STUDIO_FACEBOOK_PAGE_ACCESS_TOKEN"))
        phase = data.get("status", {}).get("publishing_phase", {})
        return phase.get("publish_status") == "published" or (phase.get("status") in ("complete", "completed") and data.get("status", {}).get("video_status") == "ready")
    if platform == "instagram":
        data, _ = call(f"https://graph.instagram.com/{VERSION}/{external_id}?fields=permalink", token=setting("STUDIO_INSTAGRAM_ACCESS_TOKEN"))
        return data.get("permalink") or False
    return False
