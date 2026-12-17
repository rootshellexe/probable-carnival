#!/usr/bin/env python3
"""
Tests for the Carnival HTTP server.
"""
import json
import subprocess
import time
import requests
import pytest
import os


@pytest.fixture(scope="module")
def server():
    """Start the server before tests and stop after."""
    # Get the directory of this test file
    test_dir = os.path.dirname(os.path.abspath(__file__))
    proc = subprocess.Popen(["python", "server.py"], cwd=test_dir)
    # Wait for server to start
    time.sleep(1)
    yield
    proc.terminate()
    proc.wait()


def test_health_endpoint(server):
    """Test that /health returns 200 with correct JSON."""
    response = requests.get("http://localhost:8080/health", timeout=5)
    assert response.status_code == 200
    data = response.json()
    assert data == {"status": "ok"}


def test_health_content_type(server):
    """Test that /health returns application/json."""
    response = requests.get("http://localhost:8080/health", timeout=5)
    assert response.headers["Content-Type"] == "application/json"


def test_404_on_unknown_path(server):
    """Test that unknown paths return 404."""
    response = requests.get("http://localhost:8080/unknown", timeout=5)
    assert response.status_code == 404
    data = response.json()
    assert data == {"error": "not found"}