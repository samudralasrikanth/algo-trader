"""Account linking and read-only verification. This module never publishes media."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import threading
import time
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode
from urllib.request import Request, urlopen


def request_json(url, form=None, token=None):
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    data = urlencode(form).encode() if form is not None else None
    if data is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    try:
        with urlopen(Request(url, data=data, headers=headers), timeout=25) as response:
            return json.load(response)
    except HTTPError as error:
        # Provider responses can echo secrets. Return a fixed, useful error instead.
        if error.code in (400, 401, 403):
            raise ValueError(f"Provider rejected authorization (HTTP {error.code}). Check token expiry, app setup and granted permissions.") from None
        raise ValueError(f"Provider request failed (HTTP {error.code}). Try again later.") from None
    except OSError:
        raise ValueError("Cannot reach the social provider. Check the network connection.") from None


class SocialAccounts:
    def __init__(self, runtime, port):
        try:
            from dotenv import load_dotenv
            load_dotenv(Path(__file__).resolve().parents[2] / ".env")
        except ImportError:
            pass
        self.path = runtime / "social.json"
        self.lock = threading.RLock()
        self.data = json.loads(self.path.read_text()) if self.path.exists() else {"config": {}, "tokens": {}, "accounts": {}}
        self.pending = {}
        self.base = os.environ.get("STUDIO_PUBLIC_BASE_URL", f"http://localhost:{port}").rstrip("/")
        self.version = os.environ.get("STUDIO_META_API_VERSION", "v27.0")

    def save(self):
        with self.lock:
            temporary = self.path.with_suffix(".tmp")
            descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(descriptor, "w") as target:
                json.dump(self.data, target, indent=2)
            temporary.replace(self.path)
            self.path.chmod(0o600)

    def setting(self, key):
        return self.data["config"].get(key) or os.environ.get(key, "")

    def status(self):
        upload_ready = (self.data["accounts"].get("youtube", {}).get("id") == "UC2hh-hkZtiHuuoc1NPo6e2w"
                        and "https://www.googleapis.com/auth/youtube.upload" in self.data["tokens"].get("youtube", {}).get("scope", "").split())
        return {"accounts": self.data["accounts"], "publishingEnabled": upload_ready, "youtubeUploadReady": upload_ready,
            "lastError": self.data.get("lastError", {}),
            "youtubeConfigured": bool(self.setting("YOUTUBE_CLIENT_ID") and self.setting("YOUTUBE_CLIENT_SECRET")),
            "youtubeCredentialsAvailable": bool(self.data["tokens"].get("youtube", {}).get("refresh_token") or self.setting("YOUTUBE_REFRESH_TOKEN")),
            "metaConfigured": bool(self.setting("META_APP_ID") and self.setting("META_APP_SECRET")),
            "callbacks": {p: self.base + "/api/studio/social/callback/" + p for p in ("youtube", "meta")},
            "permissions": {"youtube": "Read channel identity" + (" and upload videos" if upload_ready else ""), "meta": "Read managed Facebook Pages and linked Instagram professional account"}}

    def verify(self, provider):
        try:
            result = self.verify_youtube() if provider == "youtube" else self.verify_meta()
            self.data.setdefault("lastError", {}).pop(provider, None)
            self.save()
            return self.status()
        except ValueError as error:
            self.data.setdefault("lastError", {})[provider] = str(error)
            self.save()
            raise

    def configure(self, values):
        allowed = ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "META_APP_ID", "META_APP_SECRET")
        with self.lock:
            for key in allowed:
                if values.get(key):
                    if not isinstance(values[key], str) or len(values[key]) > 1000:
                        raise ValueError("Invalid app credential")
                    self.data["config"][key] = values[key].strip()
            self.save()
        return self.status()

    def start(self, provider, publish=False):
        callback = self.base + "/api/studio/social/callback/" + provider
        nonce = secrets.token_urlsafe(32)
        if provider == "youtube":
            if not self.status()["youtubeConfigured"]:
                raise ValueError("Set the Google OAuth client ID and client secret in Account setup first.")
            url = "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
                "client_id": self.setting("YOUTUBE_CLIENT_ID"), "redirect_uri": callback,
                "response_type": "code", "scope": "https://www.googleapis.com/auth/youtube.readonly" + (" https://www.googleapis.com/auth/youtube.upload" if publish else ""),
                "access_type": "offline", "prompt": "consent", "state": nonce})
        elif provider == "meta":
            if not self.status()["metaConfigured"]:
                raise ValueError("Set the Meta app ID and secret in Account setup, or connect with an existing access token.")
            url = f"https://www.facebook.com/{self.version}/dialog/oauth?" + urlencode({
                "client_id": self.setting("META_APP_ID"), "redirect_uri": callback,
                "response_type": "code", "scope": "pages_show_list,pages_read_engagement,instagram_basic", "state": nonce})
        else:
            raise ValueError("Unknown social provider")
        self.pending[nonce] = {"provider": provider, "callback": callback, "expires": time.time() + 600}
        return {"url": url}

    def callback(self, provider, query):
        value = parse_qs(query)
        state = value.get("state", [""])[0]
        pending = self.pending.pop(state, None)
        if not pending or pending["provider"] != provider or pending["expires"] < time.time():
            raise ValueError("Authorization expired or was not started here. Click Connect again.")
        if "error" in value or "code" not in value:
            raise ValueError("Account connection was cancelled or denied.")
        code = value["code"][0]
        if provider == "youtube":
            token = request_json("https://oauth2.googleapis.com/token", {
                "code": code, "client_id": self.setting("YOUTUBE_CLIENT_ID"),
                "client_secret": self.setting("YOUTUBE_CLIENT_SECRET"),
                "redirect_uri": pending["callback"], "grant_type": "authorization_code"})
            if "refresh_token" not in token:
                token["refresh_token"] = self.data["tokens"].get("youtube", {}).get("refresh_token", "")
            self.data["tokens"]["youtube"] = token
            self.save()
            return self.verify_youtube(token["access_token"])
        token = request_json(f"https://graph.facebook.com/{self.version}/oauth/access_token", {
            "client_id": self.setting("META_APP_ID"), "client_secret": self.setting("META_APP_SECRET"),
            "redirect_uri": pending["callback"], "code": code})
        self.data["tokens"]["meta"] = token
        self.save()
        return self.verify_meta(token["access_token"])

    def verify_youtube(self, token=None):
        if not token:
            refresh = self.data["tokens"].get("youtube", {}).get("refresh_token") or self.setting("YOUTUBE_REFRESH_TOKEN")
            if not refresh:
                raise ValueError("Connect a YouTube channel first.")
            response = request_json("https://oauth2.googleapis.com/token", {
                "client_id": self.setting("YOUTUBE_CLIENT_ID"), "client_secret": self.setting("YOUTUBE_CLIENT_SECRET"),
                "refresh_token": refresh, "grant_type": "refresh_token"})
            token = response["access_token"]
        # Existing upload-only credentials may only allow reading the channel ID.
        payload = request_json("https://www.googleapis.com/youtube/v3/channels?part=id&mine=true", token=token)
        items = payload.get("items", [])
        if not items:
            raise ValueError("This Google account has no accessible YouTube channel.")
        channel = items[0]["id"]
        account = {"connected": True, "id": channel, "name": "YouTube channel", "url": "https://www.youtube.com/channel/" + channel,
                   "verifiedAt": datetime.now(timezone.utc).isoformat()}
        try:
            details = request_json("https://www.googleapis.com/youtube/v3/channels?part=snippet,statistics&mine=true", token=token)["items"][0]
            account["name"] = details["snippet"]["title"]
            account["statistics"] = details.get("statistics", {})
        except ValueError:
            account["note"] = "Existing credentials identify the channel. Reconnect to grant read access for its name and statistics."
        self.data["accounts"]["youtube"] = account
        self.save()
        return self.status()

    def verify_meta(self, token=None):
        token = token or self.data["tokens"].get("meta", {}).get("access_token") or self.setting("META_ACCESS_TOKEN")
        if not token:
            raise ValueError("Connect Facebook and Instagram or provide a valid Meta access token.")
        payload = request_json(f"https://graph.facebook.com/{self.version}/me/accounts?" + urlencode({
            "fields": "id,name,instagram_business_account{id,username,followers_count,media_count}", "limit": 100}), token=token)
        pages, instagram = [], []
        for page in payload.get("data", []):
            pages.append({"id": page["id"], "name": page["name"], "url": "https://www.facebook.com/" + page["id"]})
            linked = page.get("instagram_business_account")
            if linked:
                instagram.append({"id": linked["id"], "name": linked.get("username", "Instagram account"),
                                  "url": "https://www.instagram.com/" + linked.get("username", ""),
                                  "statistics": {k: linked[k] for k in ("followers_count", "media_count") if k in linked}})
        if not pages:
            raise ValueError("No Facebook Pages returned. Check managed Page access and pages_show_list permission.")
        stamp = datetime.now(timezone.utc).isoformat()
        self.data["accounts"]["facebook"] = {"connected": True, "pages": pages, "name": pages[0]["name"], "verifiedAt": stamp}
        self.data["accounts"]["instagram"] = {"connected": bool(instagram), "pages": instagram,
            "name": instagram[0]["name"] if instagram else "No linked professional Instagram account", "verifiedAt": stamp}
        self.save()
        return self.status()

    def connect_token(self, value):
        if not isinstance(value, str) or not 10 <= len(value) <= 3000:
            raise ValueError("Provide a valid Meta access token")
        result = self.verify_meta(value)
        self.data["tokens"]["meta"] = {"access_token": value}
        self.save()
        return result
