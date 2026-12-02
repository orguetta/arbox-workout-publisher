"""Shared helpers: where the API key is stored, and a tiny Arbox HTTP client.

The key is read from the ARBOX_API_KEY environment variable, or from a file in the
user's home folder (never inside this repo). It is never printed.
Standard library only.
"""
import json
import os
import urllib.error
import urllib.request

BASE = "https://arboxserver.arboxapp.com/api/public/v3"
# Cloudflare blocks the default Python User-Agent (error 1010), so send our own.
USER_AGENT = "arbox-workout-publisher/1.0"


def home_dir():
    return os.environ.get("ARBOX_PUBLISHER_HOME") or os.path.join(
        os.path.expanduser("~"), ".config", "arbox-workout-publisher"
    )


def key_path():
    return os.path.join(home_dir(), "key")


def load_key():
    """Return the API key, or None when no key has been set up yet."""
    key = os.environ.get("ARBOX_API_KEY")
    if key and key.strip():
        return key.strip()
    try:
        with open(key_path(), encoding="utf-8") as f:
            return f.read().strip() or None
    except FileNotFoundError:
        return None


def save_key(key):
    """Store the key in a file only the current user can read. Returns the path."""
    os.makedirs(home_dir(), mode=0o700, exist_ok=True)
    path = key_path()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(key.strip() + "\n")
    os.chmod(path, 0o600)
    return path


def request(method, path, key, body=None, timeout=30):
    """Call the Arbox API. Returns (http_status, response_text)."""
    data = None
    if body is not None:
        data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        f"{BASE}/{path.lstrip('/')}",
        data=data,
        method=method,
        headers={"api-key": key, "Content-Type": "application/json", "User-Agent": USER_AGENT},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def get_data(path, key):
    """GET a list endpoint and return its `data` array. Raises RuntimeError on a non-200 answer."""
    status, text = request("GET", path, key)
    if status != 200:
        raise RuntimeError(f"GET {path.split('?')[0]} returned {status}")
    return json.loads(text)["data"]
