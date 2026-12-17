#!/usr/bin/env python3
"""
Carnival - A simple HTTP server with a /health endpoint.
"""
import json
import os
from http.server import HTTPServer, BaseHTTPRequestHandler


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/health":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            response = json.dumps({"status": "ok"})
            self.wfile.write(response.encode())
        else:
            self.send_response(404)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            response = json.dumps({"error": "not found"})
            self.wfile.write(response.encode())

    def log_message(self, format, *args):
        # Suppress default log messages
        pass


def run_server(port=8080):
    server_address = ("", port)
    httpd = HTTPServer(server_address, HealthHandler)
    print(f"Carnival server running on port {port}")
    httpd.serve_forever()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    run_server(port)