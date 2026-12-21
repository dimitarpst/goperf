"""Serve the MCP server over HTTP, for hosting. Vercel runs this module's `app`.

Claude connects to https://<host>/mcp/<GOPERF_KEY>. The key is a long random string kept
in the host's environment, and every other path answers 404. It works like an
unguessable link: whoever has the URL can use the tools, nobody else can find them.
"""

import hmac
import os

from mcp.server.transport_security import TransportSecuritySettings

from goperf.server import build_server

mcp_app = build_server(hosted=True).streamable_http_app(
    stateless_http=True,  # each request stands alone, which suits serverless hosting
    json_response=True,  # reply with plain JSON instead of an event stream
    # Host checks guard servers on localhost against DNS rebinding; this one is public.
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)


async def app(scope, receive, send):
    if scope["type"] == "http":
        if not _key_matches(scope["path"]):
            await send({"type": "http.response.start", "status": 404, "headers": []})
            await send({"type": "http.response.body", "body": b"not found"})
            return
        scope = {**scope, "path": "/mcp", "raw_path": b"/mcp"}
    # Lifespan events pass through: they start the SDK's request handling.
    await mcp_app(scope, receive, send)


def _key_matches(path: str) -> bool:
    key = os.environ.get("GOPERF_KEY", "")
    expected = f"/mcp/{key}".encode()
    # compare_digest takes the same time however much of the key matches.
    return bool(key) and hmac.compare_digest(path.rstrip("/").encode(), expected)
