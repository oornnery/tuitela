import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.ui import mentions

SECRETS = (".env", ".ENV", ".env.local", ".aws/credentials", "secrets/prod.txt", "Secrets.txt", ".git/config",
           ".netrc", ".npmrc", ".pypirc", "credentials.json", "id_ecdsa", "id_rsa.pub", "id_ed25519", "cert.p12",
           "cert.pfx", "server.PEM", "tls.key", ".ssh/known_hosts", ".gnupg/pubring.kbx", "deploy/.env/x.txt")


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    return root


def write(root: Path, name: str, text: str = "x") -> None:
    (root / name).parent.mkdir(parents=True, exist_ok=True)
    (root / name).write_text(text)


@pytest.mark.parametrize("name", SECRETS)
def test_secret_files_are_never_attached(project, name):
    write(project, name)
    assert mentions._readable(project, name) is None


def test_plain_files_are_attached(project):
    write(project, "src/app.py")
    write(project, "docs/keys.md")
    assert mentions._readable(project, "src/app.py") == project / "src/app.py"
    assert mentions._readable(project, "docs/keys.md") == project / "docs/keys.md"


def test_symlinks_to_secrets_or_outside_the_project_are_refused(project, tmp_path):
    write(project, ".env", "SECRET=1")
    write(tmp_path, "outside.txt")
    (project / "env.txt").symlink_to(project / ".env")
    (project / "out.txt").symlink_to(tmp_path / "outside.txt")
    assert mentions._readable(project, "env.txt") is None
    assert mentions._readable(project, "out.txt") is None
    assert mentions._readable(project, "../outside.txt") is None
