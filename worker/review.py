"""Loopback-only HTML review UI for persistent human decisions."""

from __future__ import annotations

import hmac
import secrets
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

from worker.queue import Queue


def make_review_server(queue: Queue, port: int = 8765) -> ThreadingHTTPServer:
    token = secrets.token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/":
                self.send_error(404)
                return
            items = queue.list_reviews()
            cards = []
            for item in items:
                image = escape(item["image_url"], quote=True)
                source = escape(item["source_url"], quote=True)
                values = [item[key] or "—" for key in
                          ("character_id", "image_id", "variant_id", "concern", "evidence",
                           "recommendation")]
                details = "".join(f"<dt>{label}</dt><dd>{escape(str(value))}</dd>" for label, value in zip(
                    ("人物", "图片编号", "服装阶段", "疑点", "现有证据", "建议"), values))
                buttons = "".join(
                    f'<button name="decision" value="{decision}">{decision}</button>'
                    for decision in ("APPROVE", "REJECT", "DEFER"))
                cards.append(
                    f'<article><img src="{image}" alt="{escape(str(values[1]))}">'
                    f'<dl>{details}</dl><p><a href="{source}" rel="noreferrer">查看来源</a></p>'
                    f'<form method="post"><input type="hidden" name="csrf" value="{token}">'
                    f'<input type="hidden" name="review_id" value="{escape(item["review_id"])}">'
                    f'{buttons}</form></article>'
                )
            body = ("<!doctype html><meta charset=utf-8><title>Twelve Kingdoms review</title>"
                    "<style>body{font:16px sans-serif;max-width:1000px;margin:2rem auto}"
                    "article{border:1px solid #aaa;padding:1rem;margin:1rem 0;display:grid;"
                    "grid-template-columns:minmax(200px,40%) 1fr;gap:1rem}img{max-width:100%;"
                    "max-height:70vh;object-fit:contain}dt{font-weight:bold}dd{margin-bottom:.6rem}"
                    "button{margin:.5rem;padding:.7rem}</style>"
                    "<h1>待人工确认</h1>" + ("".join(cards) or "<p>当前没有待确认项目。</p>"))
            data = body.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self' https:; form-action 'self';")
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            if self.path != "/" or self.headers.get("Host", "").split(":")[0] not in (
                    "127.0.0.1", "localhost"):
                self.send_error(403)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 8192:
                    raise ValueError
                form = parse_qs(self.rfile.read(length).decode("utf-8"), strict_parsing=True)
                supplied = form.get("csrf", [""])[0]
                review_id = form.get("review_id", [""])[0]
                decision = form.get("decision", [""])[0]
                if not hmac.compare_digest(supplied, token):
                    self.send_error(403)
                    return
                if not queue.decide_review(review_id, decision):
                    self.send_error(409, "review is missing or already decided")
                    return
            except (ValueError, UnicodeError):
                self.send_error(400)
                return
            self.send_response(303)
            self.send_header("Location", "/")
            self.end_headers()

        def log_message(self, fmt, *args):
            return

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
