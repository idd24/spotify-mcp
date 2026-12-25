# spotify-mcp

An MCP server that lets an AI assistant search Spotify, add songs to your playlists, and see your top artists and songs.

## Tools

| Tool | What it does |
| --- | --- |
| `search_tracks` | Search for tracks by title, artist, or both (up to 10 results) |
| `list_playlists` | List your playlists (first 50) |
| `monthly_wrapped` | Your top 3 artists and top 3 songs from roughly the last 4 weeks |
| `add_to_playlist` | Add one track to a playlist; `dry_run` previews the track without adding it |

## Setup

Requires Python 3.14+ and [uv](https://docs.astral.sh/uv/).

1. Create an app in the [Spotify developer dashboard](https://developer.spotify.com/dashboard) and add this redirect URI:

   ```
   http://127.0.0.1:8888/callback
   ```

2. Copy the example env file and fill in your app's client ID and secret:

   ```sh
   cp .env.example .env
   ```

3. Install dependencies and log in to Spotify through your browser:

   ```sh
   uv sync
   uv run auth.py
   ```

   This saves a token to `.spotify_token.json`. Keep that file and `.env` private; both are gitignored.

4. Copy the example MCP config and replace `/path/to/spotify-mcp` with the full path to this folder:

   ```sh
   cp .mcp.json.example .mcp.json
   ```

## Tests

The tests need `.env` to exist, but don't call Spotify:

```sh
uv run pytest
```
