"""Loopback REST and MCP arithmetic provider used by the tutorial."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
from threading import Event

VERSION = "2026-07-28"
SERVER_INFO = {"name": "arithmetic-tutorial", "version": "1.0.0"}


class LoopbackServer(ThreadingHTTPServer):
    def __init__(self):
        self.square_requested = Event()
        self.resume_square = Event()
        self.resume_square.set()
        super().__init__(("127.0.0.1", 0), ArithmeticProvider)


class ArithmeticProvider(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        if not 0 < length <= 16 * 1024:
            self.send_error(400)
            return
        try:
            request = json.loads(self.rfile.read(length))
            if self.path == "/mcp":
                response = self.mcp(request)
            elif self.path == "/v4":
                operands = re.fullmatch(r"\(([-+0-9.eE]+)\)\+\(([-+0-9.eE]+)\)", request["expr"])
                if operands is None:
                    raise ValueError("Expected the tutorial's addition expression")
                response = {"result": str(sum(map(float, operands.groups()))), "error": None}
            elif self.path == "/square":
                self.server.square_requested.set()
                if not self.server.resume_square.wait(timeout=10):
                    self.send_error(503)
                    return
                response = {"value": request["value"] ** 2}
            else:
                self.send_error(404)
                return
            payload = json.dumps(response, allow_nan=False).encode()
        except (KeyError, TypeError, ValueError, OverflowError, ZeroDivisionError):
            self.send_error(400)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        try:
            self.wfile.write(payload)
        except BrokenPipeError:
            # Cancelling the client may close the socket before this reply.
            pass

    def mcp(self, request):
        method = request["method"]
        if method == "server/discover":
            result = {"supportedVersions": [VERSION], "capabilities": {"tools": {}},
                      "ttlMs": 0, "cacheScope": "private"}
        elif method == "tools/call":
            params = request["params"]
            args = params["arguments"]
            if params["name"] == "add":
                output = {"sum": args["a"] + args["b"]}
            elif params["name"] == "divide":
                output = {"value": args["a"] / args["b"]}
            else:
                raise ValueError("Only the tutorial's add and divide are served")
            result = {"content": [{"type": "text", "text": json.dumps(output)}],
                      "structuredContent": output, "isError": False}
        else:
            raise ValueError("Unsupported tutorial method")
        result.update(resultType="complete", _meta={"io.modelcontextprotocol/serverInfo": SERVER_INFO})
        return {"jsonrpc": "2.0", "id": request["id"], "result": result}
