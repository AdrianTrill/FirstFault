"""Lets FirstFault read the metrics and traces of SREGym.

SREGym offers them through MCP servers, and FirstFault reads the APIs of Prometheus and Jaeger. So
this answers the few requests that FirstFault makes, by asking those servers.
"""

import ast
import asyncio
import json
import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from typing import Any
from urllib.parse import parse_qsl, urlsplit

type Ask = Callable[..., str]


@contextmanager
def bridge() -> Iterator[str]:
    """Give the address under which /prometheus and /jaeger answer."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()


def answer(path: str, query: dict[str, str], ask: Ask) -> dict[str, Any]:
    """Translate one request, and the reply of the MCP server."""
    match path:
        case "/prometheus/api/v1/query_range":
            seconds = round(float(query["end"]) - float(query["start"]))
            subquery = f"{query['query']}[{seconds}s:{query['step']}s]"
            return {"data": _read(ask("prometheus", "get_metrics", query=subquery))}
        case "/prometheus/api/v1/query":
            return {"data": _read(ask("prometheus", "get_metrics", query=query["query"]))}
        case "/prometheus/api/v1/alerts":
            firing = ask("prometheus", "get_alerts")
            alerts = [] if firing == "No firing alerts" else _read(firing)
            return {"data": {"alerts": alerts}}
        case "/jaeger/api/services":
            return {"data": _read(ask("jaeger", "get_services"))}
        case "/jaeger/api/traces":
            minutes = round((int(query["end"]) - int(query["start"])) / 60e6)
            service = query["service"]
            traces = ask("jaeger", "get_traces", service=service, last_n_minutes=minutes)
            return {"data": _read(traces)}
    raise ValueError(f"FirstFault never asks for {path}")


def _read(reply: str) -> Any:
    """The servers print Python values, or a sentence if something went wrong."""
    try:
        return ast.literal_eval(reply)
    except (SyntaxError, ValueError) as error:
        raise ValueError(reply[:300]) from error


def _ask_server(server: str, tool: str, **arguments: Any) -> str:
    # Only the agent's container has this library.
    from mcp import ClientSession
    from mcp.client.sse import sse_client

    async def call() -> str:
        address = f"{os.environ['MCP_SERVER_URL']}/{server}/sse"
        async with sse_client(address) as streams, ClientSession(*streams) as session:
            await session.initialize()
            result = await session.call_tool(tool, arguments)
            return "".join(getattr(part, "text", "") for part in result.content)

    return asyncio.run(call())


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        url = urlsplit(self.path)
        try:
            status, body = 200, answer(url.path, dict(parse_qsl(url.query)), _ask_server)
        except Exception as error:
            status, body = 502, {"error": f"{type(error).__name__}: {error}"}
            print(self.path[:200], body, flush=True)
        text = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(text)))
        self.end_headers()
        self.wfile.write(text)

    def log_message(self, *_: object) -> None: ...
