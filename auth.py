"""Spotify Authorization Code flow: log in through the browser, get a token.

Call get_access_token() to get a valid token; it logs in or refreshes as needed.
"""

import json
import os
import secrets
import sys
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse
from fastmcp.exceptions import ToolError

import httpx
from dotenv import load_dotenv

load_dotenv()

CLIENT_ID = os.environ["SPOTIFY_CLIENT_ID"]
CLIENT_SECRET = os.environ["SPOTIFY_CLIENT_SECRET"]

# Must exactly match a redirect URI in your Spotify app's settings.
REDIRECT_URI = "http://127.0.0.1:8888/callback"
SCOPE = "playlist-read-private playlist-modify-private playlist-modify-public user-top-read"  # space-separated; delete TOKEN_FILE after changing
TOKEN_FILE = Path(__file__).parent / ".spotify_token.json"


class InvalidGrantError(RuntimeError):
    """The refresh token has expired or been revoked, so the user must log in again."""


def get_authorization_code() -> str:
    """Send the user to Spotify to log in, and catch the code it sends back."""
    state = secrets.token_urlsafe(16)
    callback = {}

    class CallbackHandler(BaseHTTPRequestHandler):
        timeout = 5  # don't let an idle browser connection block the server

        def do_GET(self):
            url = urlparse(self.path)
            if url.path != "/callback":
                self.send_error(404)
                return
            callback.update({k: v[0] for k, v in parse_qs(url.query).items()})
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"You can close this tab and return to the terminal.")

        def log_message(self, *args):
            pass  # keep the code out of the terminal output

    params = {
        "client_id": CLIENT_ID,
        "response_type": "code",
        "redirect_uri": REDIRECT_URI,
        "scope": SCOPE,
        "state": state,
    }
    auth_url = f"https://accounts.spotify.com/authorize?{urlencode(params)}"

    with HTTPServer(("127.0.0.1", 8888), CallbackHandler) as server:
        # stderr, because an MCP server uses stdout for its own messages
        print(
            f"Opening Spotify login. If nothing opens, go to:\n{auth_url}\n",
            file=sys.stderr,
        )
        webbrowser.open(auth_url)
        while not callback:
            server.handle_request()

    if callback.get("state") != state:
        raise RuntimeError("State mismatch: ignoring this login response")
    if "error" in callback:
        raise RuntimeError(f"Spotify login failed: {callback['error']}")
    return callback["code"]


def request_token(data: dict) -> dict:
    response = httpx.post(
        "https://accounts.spotify.com/api/token",
        data=data,
        auth=(CLIENT_ID, CLIENT_SECRET),
    )
    if response.status_code == 400 and "invalid_grant" in response.text:
        raise InvalidGrantError(f"Spotify rejected the grant: {response.text}")
    if response.is_error:
        raise RuntimeError(f"Token request failed: {response.status_code} {response.text}")
    return response.json()


def save_token(token: dict) -> dict:
    token["expires_at"] = time.time() + token["expires_in"]
    # 0o600: only your user account can read the file
    fd = os.open(TOKEN_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(token, f, indent=2)
    return token


def login() -> dict:
    """Log in through the browser and save the token."""
    return save_token(
        request_token(
            {
                "grant_type": "authorization_code",
                "code": get_authorization_code(),
                "redirect_uri": REDIRECT_URI,
            }
        )
    )


def refresh(token: dict) -> dict:
    """Get a new access token without a browser login, and save it."""
    new = request_token(
        {"grant_type": "refresh_token", "refresh_token": token["refresh_token"]}
    )
    # Spotify doesn't always send a new refresh token; if not, keep the old one.
    return save_token({**token, **new})

LOGIN_NEEDED = "Not logged in to Spotify. Retrying will not work. Ask the user to run 'uv run auth.py' in the spotify-mcp folder, then try again."


def get_access_token() -> str:
    """Return a valid access token, refreshing if needed. Never opens a browser."""
    if not TOKEN_FILE.exists():
        raise ToolError(LOGIN_NEEDED)

    token = json.loads(TOKEN_FILE.read_text())
    if time.time() < token["expires_at"] - 60:
        return token["access_token"]

    try:
        return refresh(token)["access_token"]
    except InvalidGrantError:
        raise ToolError(LOGIN_NEEDED)


if __name__ == "__main__":
    login()
    print(f"Logged in. Token saved to {TOKEN_FILE.name}")