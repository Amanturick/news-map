# -*- coding: utf-8 -*-
"""Локальный сервер карты происшествий: http://localhost:8765"""
import json, os, threading, time
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
import collect

os.chdir(os.path.dirname(os.path.abspath(__file__)))

def refresh():
    try:
        collect.main()
    except Exception as e:
        print("[refresh error]", e)

class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/api/events":
            try:
                with open("data.json", encoding="utf-8") as f:
                    body = f.read()
            except FileNotFoundError:
                body = '{"events":[],"count":0}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body.encode("utf-8"))
        elif self.path.startswith("/refresh"):
            refresh()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write("ok".encode())
        else:
            super().do_GET()
    def log_message(self, *a):
        pass

def loop():
    while True:
        time.sleep(1800)  # обновление каждые 30 минут
        refresh()

if __name__ == "__main__":
    if not os.path.exists("data.json"):
        refresh()
    threading.Thread(target=loop, daemon=True).start()
    print("http://localhost:8765")
    ThreadingHTTPServer(("127.0.0.1", 8765), Handler).serve_forever()