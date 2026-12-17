#!/usr/bin/env python3
"""
Tests for the Carnival HTTP server.
"""
import json
import threading
import requests
import pytest
from http.server import HTTPServer
from server import HealthHandler


@pytest.fixture(scope="module")
def server():
    """Start the server on a random port in a daemon thread before tests and stop after."""
    httpd = HTTPServer(("127.0.0.1", 0), HealthHandler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{port}"
    httpd.shutdown()
    httpd.server_close()


def test_health_endpoint(server):
    """Test that /health returns 200 with correct JSON."""
    response = requests.get(f"{server}/health", timeout=5)
    assert response.status_code == 200
    data = response.json()
    assert data == {"status": "ok"}


def test_health_content_type(server):
    """Test that /health returns application/json."""
    response = requests.get(f"{server}/health", timeout=5)
    assert response.headers["Content-Type"] == "application/json"


def test_404_on_unknown_path(server):
    """Test that unknown paths return 404."""
    response = requests.get(f"{server}/unknown", timeout=5)
    assert response.status_code == 404
    data = response.json()
    assert data == {"error": "not found"}