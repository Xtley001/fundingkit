from importlib.metadata import distribution
from pathlib import Path


def test_wheel_contains_license_texts() -> None:
    package = distribution("fundingkit")
    paths = package.files or []
    for license_name in ("LICENSE-MIT", "LICENSE-APACHE"):
        matches = [p for p in paths if p.name == license_name]
        assert len(matches) == 1, f"missing or duplicated {license_name}"
        root = Path(__file__).resolve().parents[3]
        assert matches[0].read_text(encoding="utf8").splitlines() == (
            root / license_name
        ).read_text(encoding="utf8").splitlines()


def test_wheel_record_omits_local_bytecode() -> None:
    # Installers may compile .pyc files locally, but wheel-shipped files have hashes.
    paths = distribution("fundingkit").files or []
    assert all(p.hash is None or p.suffix != ".pyc" for p in paths)
