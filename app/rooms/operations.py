"""Read-only view of the existing private fleet hub."""
import json
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler


FEED = "http://127.0.0.1:8917/fleet.json"
MAX_FEED = 1_000_000


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def status(ctx, data):
    user = ctx.workspace.require_session(ctx.token)
    if not ctx.workspace.feedback_owner(user):
        return {"error": "Operations requires the verified OneRoom owner profile."}

    try:
        opener = build_opener(ProxyHandler({}), NoRedirect())
        with opener.open(FEED, timeout=15) as response:
            raw = response.read(MAX_FEED + 1)
        if len(raw) > MAX_FEED:
            raise ValueError("Fleet feed too large")
        feed = json.loads(raw)
        devices = []
        for device in feed["devices"]:
            t3 = device["t3"]
            devices.append({
                "name": device["name"],
                "live": device["live"],
                "seen": device["seen"],
                "error": bool(t3.get("error")),
                "threads": [
                    {key: row.get(key) for key in ("title", "project", "state", "why", "last")}
                    for row in t3.get("threads", [])
                ] if device["live"] and not t3.get("error") else [],
            })
        return {"at": feed["at"], "devices": devices}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {"error": "The private fleet feed is unavailable. Try refreshing."}


ACTIONS = {"status": status}
