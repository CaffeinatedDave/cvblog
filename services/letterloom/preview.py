"""Serve the Lambda handler on localhost for a Hugo preview."""

from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import app


class DailyPreview(BaseHTTPRequestHandler):
    def do_GET(self):
        response = app.handler({"requestContext": {"http": {"method": "GET"}}}, None)
        self.send_response(response["statusCode"])
        self.send_header("Access-Control-Allow-Origin", "*")
        for key, value in response["headers"].items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(response["body"].encode())


if __name__ == "__main__":
    app.WORD_LIST = Path(__file__).resolve().parents[2] / "static/projects/letterloom/enable.txt"
    HTTPServer(("127.0.0.1", 8765), DailyPreview).serve_forever()
