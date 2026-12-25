from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from auth import get_access_token
from typing import Annotated
from pydantic import Field
import httpx

mcp = FastMCP(
    "spotify-mcp",
    instructions="""
    Search Spotify, add songs to the user's playlists, and show their top artists and songs.

    If several tracks or playlists could match what the user asked for, ask which one they mean.
    If the user's request is vague, call add_to_playlist with dry_run first and confirm before adding.
    Adding the same track twice creates a duplicate, so do not repeat an add that succeeded.
    """,
)

def check_response(response, fix: str):
    """Turn a failed Spotify response into an error the AI can act on."""
    if response.is_success:
        return

    status = response.status_code
    relogin = "delete .spotify_token.json and run 'uv run auth.py' in the spotify-mcp folder"

    if status in (400, 404):
        raise ToolError(f"Spotify rejected the request ({status}). Retrying with the same values will not work. {fix}")
    if status == 401:
        raise ToolError(f"Spotify login is invalid or expired (401). Retrying will not work. Ask the user to {relogin}, then try again.")
    if status == 403:
        raise ToolError(f"Spotify refused this action (403). Retrying will not work. If this is a playlist, check that the user owns it. Otherwise the login may be missing a permission: ask the user to check SCOPE in auth.py, then {relogin}.")
    if status == 429:
        wait = response.headers.get("Retry-After", "a few")
        raise ToolError(f"Rate limited by Spotify. Wait {wait} seconds, then retry.")
    raise ToolError(f"Spotify error ({status}). This may be temporary. Retry once, then tell the user.")

@mcp.tool(annotations={"readOnlyHint": True})
def search_tracks(query: str, limit: Annotated[int, Field(ge=1, le=10)] = 5) -> list[dict]:
    """
    Search Spotify's catalog for tracks by song title, artist, or both.
    Returns the best matches, each with its name, artist, and Spotify track id.
    Example query: "Bohemian Rhapsody Queen"
    """
    response = httpx.get(
        "https://api.spotify.com/v1/search",
        params={"q": query, "type": "track", "limit": limit},
        headers={"Authorization": f"Bearer {get_access_token()}"},
    )

    check_response(response, "Make sure query is not empty and limit is between 1 and 10.")
    tracks = response.json()["tracks"]["items"]

    results = []
    for track in tracks:
        results.append({
            "name": track["name"],
            "artist": ", ".join(artist["name"] for artist in track["artists"]),
            "id": track["id"],
        })

    return results

@mcp.tool(annotations={"readOnlyHint": True})
def list_playlists() -> list[dict]:
    """
    Lists the current user's Spotify playlists. 
    Returns each playlist's name, id and owner. 
    Only playlists the user owns, or collaborative ones, can be added to.
    """

    response = httpx.get(
        "https://api.spotify.com/v1/me/playlists",
        params={"limit": 50},
        headers={"Authorization": f"Bearer {get_access_token()}"},
    )

    check_response(response, "This tool takes no inputs, so tell the user it failed.")
    playlists = response.json()["items"]

    results = []
    for playlist in playlists:
        results.append({
            "name": playlist["name"],
            "id": playlist["id"],
            "owner": playlist["owner"]["display_name"],
        })

    return results

@mcp.tool(annotations={"readOnlyHint": True})
def monthly_wrapped() -> dict:
    """
    Get the user's monthly Spotify Wrapped: their top 3 artists and top 3 songs, best first.
    Covers approximately the last 4 weeks, not a calendar month. Other periods are not available.
    Spotify gives only the ranking, so do not state play counts or listening time.
    """
    top = {}
    for kind in ("artists", "tracks"):
        response = httpx.get(
            f"https://api.spotify.com/v1/me/top/{kind}",
            params={"time_range": "short_term", "limit": 3},
            headers={"Authorization": f"Bearer {get_access_token()}"},
        )
        check_response(response, "This tool takes no inputs, so tell the user it failed.")
        top[kind] = response.json()["items"]

    return {
        "period": "approximately the last 4 weeks",
        "top_artists": [artist["name"] for artist in top["artists"]],
        "top_songs": [
            {
                "name": track["name"],
                "artist": ", ".join(artist["name"] for artist in track["artists"]),
                "id": track["id"],
            }
            for track in top["tracks"]
        ],
    }

@mcp.tool(annotations={
    "readOnlyHint": False,
    "destructiveHint": False,
    "idempotentHint": False,
})
def add_to_playlist(track_id: str, playlist_id:str, dry_run: bool = False) -> dict:
    """
    Adds one track to one of the user's Spotify playlists.
    This changes the user's account.

    track_id: the id of a track, as returned by search_tracks.
    playlist_id: the id of a playlist, as returned by list_playlists.
    dry_run: if true, returns what would be added without changing anything.
    Use ids exactly as returned. Names will not work.
    """

    if dry_run:
        track = httpx.get(
            f"https://api.spotify.com/v1/tracks/{track_id}",
            headers={"Authorization": f"Bearer {get_access_token()}"},
        )
        check_response(track, "Check track_id: get it from search_tracks.")
        return {
            "status": "preview only, nothing was added",
            "track": track.json()["name"],
            "playlist_id": playlist_id,
        }

    response = httpx.post(
        f"https://api.spotify.com/v1/playlists/{playlist_id}/items",
        json={"uris": [f"spotify:track:{track_id}"]},
        headers={"Authorization": f"Bearer {get_access_token()}"},
    )

    check_response(response, "Check both ids: get track_id from search_tracks and playlist_id from list_playlists.")
    
    return {
        "status": "added",
        "track_id": track_id,
        "playlist_id": playlist_id,
    }

if __name__ == "__main__":
    mcp.run()
