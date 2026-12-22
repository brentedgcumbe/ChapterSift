"""Check the public Docker port and the install instructions together."""

import os
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_private_host_port_and_internal_service():
    compose = yaml.safe_load((ROOT / "compose.yaml").read_text())
    finder = compose["services"]["finder"]
    assert finder["ports"] == ["${FINDER_BIND:-127.0.0.1}:${FINDER_PORT:-18787}:8787"]
    assert "FINDER_PORT" not in finder["environment"]
    assert "FINDER_PORT=18787" in (ROOT / ".env.example").read_text().splitlines()
    assert "http://127.0.0.1:8787/health" in (ROOT / "Dockerfile").read_text()
    for launcher in ("Start.cmd", "Start.command"):
        assert "docker compose port finder 8787" in (ROOT / launcher).read_text()


@pytest.mark.parametrize("filename", ["README.md", "docs/Guide.md", "Preview.html"])
def test_startup_links(filename):
    content = (ROOT / filename).read_text()
    assert "http://localhost:18787" in content
    assert "http://localhost:8787" not in content
    if filename.endswith(".md"):
        assert "ssh -N -L 18787:127.0.0.1:18787 user@server" in content


@pytest.mark.skipif(os.name != "posix", reason="POSIX launcher")
@pytest.mark.parametrize("port", [18787, 18788])
def test_launcher_uses_published_port(tmp_path, port):
    # Substitute Docker so this test can exercise the launcher without starting a service.
    docker = tmp_path / "docker"
    docker.write_text(
        """#!/bin/sh
case "$*" in
  "compose version"|info|"compose up -d --build"|"compose exec -T finder "*) exit 0 ;;
  "compose port finder 8787") echo "127.0.0.1:$TEST_PORT" ;;
  *) exit 1 ;;
esac
"""
    )
    docker.chmod(0o755)
    result = subprocess.run(
        ["sh", str(ROOT / "Start.command")],
        env={
            **os.environ,
            "PATH": f"{tmp_path}:{os.environ['PATH']}",
            "TEST_PORT": str(port),
            "SSH_CONNECTION": "test",
        },
        capture_output=True,
        text=True,
        timeout=5,
        check=True,
    )
    assert f"Open http://localhost:{port} " in result.stdout
    assert f"ssh -N -L {port}:127.0.0.1:{port} user@server" in result.stdout
