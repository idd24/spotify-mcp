import asyncio

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from main import mcp


def test_agent_sees_all_tools():
    async def run():
        async with Client(mcp) as client:
            return await client.list_tools()

    names = {tool.name for tool in asyncio.run(run())}
    assert names == {"search_tracks", "list_playlists", "add_to_playlist", "monthly_wrapped"}


def test_limit_over_10_is_rejected():
    async def run():
        async with Client(mcp) as client:
            await client.call_tool("search_tracks", {"query": "Queen", "limit": 50})

    with pytest.raises(ToolError, match="less than or equal to 10"):
        asyncio.run(run())
