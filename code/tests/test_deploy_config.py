"""Checks for the deploy setup in deploy/ and .github/workflows/deploy.yml.

The compose tests use `docker compose config` and are skipped when Docker is
not available. The script syntax tests need bash.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DEPLOY = ROOT / "deploy"
COMPOSE_FILE = DEPLOY / "docker-compose.prod.yml"

FULL_ENV = {
    "APP_ENV": "production",
    "POSTGRES_PASSWORD": "db-secret",
    "ADMIN_EMAIL": "admin@example.com",
    "ADMIN_PASSWORD": "admin-secret",
    "DOMAIN": "app.example.com",
    "REGISTRY": "ghcr.io",
    "IMAGE_NAME": "owner/repo",
    "IMAGE_TAG": "v1.2.3",
}

# Variables the prod compose file reads. They are removed from the inherited
# environment so values from the developer's shell cannot leak into the tests.
COMPOSE_VARS = {
    *FULL_ENV, "POSTGRES_USER", "POSTGRES_DB", "EMBEDDING_DIM", "AUTH_ENABLED",
    "USER_MANAGEMENT_ENABLED", "SESSION_TTL_MINUTES", "HTTP_PORT", "HTTPS_PORT",
    "COMPOSE_PROJECT_NAME", "COMPOSE_FILE", "COMPOSE_ENV_FILES",
}


def find_bash() -> str | None:
    """A working bash. On Windows `bash` may be the WSL stub, so prefer Git Bash."""
    candidates = [shutil.which("bash")]
    if os.name == "nt":
        git = shutil.which("git")
        if git:
            candidates.insert(0, str(Path(git).resolve().parents[1] / "bin" / "bash.exe"))
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            ok = subprocess.run([candidate, "-c", "true"], capture_output=True).returncode == 0
            if ok:
                return candidate
    return None


BASH = find_bash()
needs_docker = pytest.mark.skipif(shutil.which("docker") is None, reason="docker is not installed")
needs_bash = pytest.mark.skipif(BASH is None, reason="no working bash")


def compose_config(env: dict[str, str]) -> subprocess.CompletedProcess:
    keep = {k: v for k, v in os.environ.items() if k.upper() not in COMPOSE_VARS}
    result = subprocess.run(
        ["docker", "compose", "-f", str(COMPOSE_FILE), "--project-directory", str(DEPLOY),
         "config", "--format", "json"],
        env={**keep, **env},
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if result.returncode != 0 and "Cannot connect" in result.stderr:
        pytest.skip("docker is not reachable")
    return result


@needs_docker
def test_prod_compose_is_valid_and_only_caddy_publishes_ports():
    result = compose_config(FULL_ENV)
    assert result.returncode == 0, result.stderr
    services = json.loads(result.stdout)["services"]
    assert set(services) == {"db", "backend", "frontend", "caddy"}
    for name in ("db", "backend", "frontend"):
        assert not services[name].get("ports"), f"{name} must not publish ports"
    published = sorted(int(p["published"]) for p in services["caddy"]["ports"])
    assert published == [80, 443]


@needs_docker
def test_prod_compose_uses_registry_images_and_app_env():
    services = json.loads(compose_config(FULL_ENV).stdout)["services"]
    assert services["backend"]["image"] == "ghcr.io/owner/repo-backend:v1.2.3"
    assert services["frontend"]["image"] == "ghcr.io/owner/repo-frontend:v1.2.3"
    assert "build" not in services["backend"]
    assert services["backend"]["environment"]["APP_ENV"] == "production"
    assert all(services[s]["restart"] == "unless-stopped" for s in services)


@needs_docker
@pytest.mark.parametrize(
    "missing",
    ["APP_ENV", "POSTGRES_PASSWORD", "ADMIN_EMAIL", "ADMIN_PASSWORD", "DOMAIN", "IMAGE_TAG"],
)
def test_prod_compose_requires_variable(missing):
    env = {k: v for k, v in FULL_ENV.items() if k != missing}
    result = compose_config(env)
    assert result.returncode != 0
    assert missing in result.stderr


@needs_bash
@pytest.mark.parametrize("script", ["deploy.sh", "server-setup.sh"])
def test_scripts_have_valid_bash_syntax(script):
    result = subprocess.run([BASH, "-n", str(DEPLOY / script)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("name", ["deploy.sh", "server-setup.sh", "Caddyfile", "docker-compose.prod.yml"])
def test_deploy_files_use_lf_line_endings(name):
    assert b"\r\n" not in (DEPLOY / name).read_bytes()


@needs_bash
def test_deploy_script_requires_image_tag(tmp_path):
    script = tmp_path / "deploy.sh"
    script.write_bytes((DEPLOY / "deploy.sh").read_bytes())
    env = {k: v for k, v in os.environ.items() if k != "IMAGE_TAG"}
    env.update(REGISTRY="ghcr.io", IMAGE_NAME="owner/repo")
    result = subprocess.run([BASH, str(script)], env=env, capture_output=True, text=True)
    assert result.returncode != 0
    assert "IMAGE_TAG" in result.stderr


@needs_bash
def test_deploy_script_requires_env_file(tmp_path):
    script = tmp_path / "deploy.sh"
    script.write_bytes((DEPLOY / "deploy.sh").read_bytes())
    env = {**os.environ, "REGISTRY": "ghcr.io", "IMAGE_NAME": "o/r", "IMAGE_TAG": "v1"}
    result = subprocess.run([BASH, str(script)], env=env, capture_output=True, text=True)
    assert result.returncode != 0
    assert ".env is missing" in result.stderr


def test_workflow_triggers_and_environments():
    text = (ROOT / ".github" / "workflows" / "deploy.yml").read_text(encoding="utf-8")
    assert "branches: [staging]" in text
    assert 'tags: ["v*"]' in text
    assert "workflow_dispatch:" in text
    assert "environment=production" in text and "environment=staging" in text
    # Secrets are only read from the GitHub environment, never hard-coded.
    for secret in ("SSH_HOST", "SSH_USER", "SSH_PRIVATE_KEY", "SSH_KNOWN_HOSTS"):
        assert f"secrets.{secret}" in text
