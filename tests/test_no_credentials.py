"""The repo must hold no credentials: no key files, no key material, no passwords in profiles."""

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PATTERNS = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r'"type"\s*:\s*"service_account"'),
    re.compile(r'"private_key(_id)?"\s*:'),
    re.compile(r"AIza[0-9A-Za-z_\-]{35}"),  # Google API key
    re.compile(r"ghp_[0-9A-Za-z]{36}"),  # GitHub token
    re.compile(r"AKIA[0-9A-Z]{16}"),  # AWS access key
]
SKIP_SUFFIXES = {".parquet", ".png", ".duckdb"}


def tracked_files() -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    return [ROOT / f for f in out if (ROOT / f).is_file()]


def test_no_credential_strings_in_repo():
    this = Path(__file__).resolve()
    hits = []
    for path in tracked_files():
        if path.suffix in SKIP_SUFFIXES or path.resolve() == this:
            continue
        text = path.read_text(errors="ignore")
        hits += [f"{path.relative_to(ROOT)}: {p.pattern}" for p in PATTERNS if p.search(text)]
    assert not hits, "credential-looking strings found:\n" + "\n".join(hits)


def test_profiles_hold_no_secrets():
    text = (ROOT / "dbt" / "profiles.yml").read_text()
    for key in ("password", "private_key", "keyfile", "token", "client_secret"):
        assert not re.search(rf"^\s*{key}\s*:", text, re.M), f"profiles.yml sets {key}"
    assert "method: oauth" in text  # BigQuery uses Application Default Credentials


def test_no_key_files():
    bad = [p for p in tracked_files() if re.search(r"(key|credentials).*\.json$", p.name)]
    assert not bad, bad
