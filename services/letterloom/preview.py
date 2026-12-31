"""Serve the Lambda handler on localhost for a Hugo preview."""

from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import app
from scores import ScoreConflict


class MemoryPlayerStore:
    def __init__(self):
        self.players = {}
        self.names = set()

    def find_name(self, player_key):
        return self.players.get(player_key)

    def claim_name(self, player_key, display_name):
        if player_key in self.players or display_name in self.names:
            return False
        self.players[player_key] = display_name
        self.names.add(display_name)
        return True


class MemoryScoreStore:
    def __init__(self):
        self.scores = {}
        self.leaderboards = {}
        self.attempts = {}

    def read(self, day, player_key):
        return self.scores.get((day, player_key)), self.leaderboards.get(day)

    def day_scores(self, day):
        return (score for (score_day, _), score in self.scores.items() if score_day == day)

    def day_state(self, day):
        return self.leaderboards.get(day, {})

    def has_attempt(self, attempt):
        return (attempt["player"], attempt["attemptKey"]) in self.attempts

    def record_attempt(self, attempt):
        self.attempts.setdefault((attempt["player"], attempt["attemptKey"]), attempt)

    def write(self, score, previous, state, old_state, attempt):
        if (previous, old_state) != self.read(score["date"], score["player"]):
            raise ScoreConflict()
        if attempt and self.has_attempt(attempt):
            raise ScoreConflict()
        self.scores[score["date"], score["player"]] = score
        self.leaderboards[score["date"]] = state
        if attempt:
            self.record_attempt(attempt)


class DailyPreview(BaseHTTPRequestHandler):
    def send_cors_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST")
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_cors_headers()
        self.end_headers()

    def dispatch(self):
        length = int(self.headers.get("Content-Length", 0))
        url = urlsplit(self.path)
        response = app.handler({
            "rawPath": url.path,
            "queryStringParameters": dict(parse_qsl(url.query)),
            "headers": {name.lower(): value for name, value in self.headers.items()},
            "requestContext": {"http": {"method": self.command}},
            "body": self.rfile.read(length),
        }, None)
        self.send_response(response["statusCode"])
        self.send_cors_headers()
        for key, value in response["headers"].items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(response["body"].encode())

    do_GET = do_POST = dispatch


if __name__ == "__main__":
    package = Path(__file__).resolve().with_name(".build")
    app.WORD_LIST = package / "enable.txt"
    app.SEED_LIST = package / "rack-seeds.txt"
    if not app.WORD_LIST.is_file() or not app.SEED_LIST.is_file():
        raise SystemExit("Run make -C services/letterloom package before starting the preview")
    players = MemoryPlayerStore()
    scores = MemoryScoreStore()
    app.players.player_store = lambda: players
    app.scores.score_store = lambda: scores
    HTTPServer(("127.0.0.1", 8765), DailyPreview).serve_forever()
