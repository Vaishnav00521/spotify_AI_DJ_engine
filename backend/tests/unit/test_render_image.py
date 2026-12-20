from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]


def _lines(name: str) -> list[str]:
    return (BACKEND / name).read_text(encoding="utf-8").splitlines()


def test_the_entrypoint_gives_the_dropped_user_its_own_home_before_any_setpriv():
    lines = _lines("render-entrypoint.sh")
    home = next(i for i, line in enumerate(lines) if line.strip() == "export HOME=/home/app")
    first_drop = next(i for i, line in enumerate(lines) if "setpriv" in line)
    assert home < first_drop


def test_the_audio_bake_step_also_runs_with_that_home():
    bake = next(line for line in _lines("Dockerfile.render") if "generate_audio" in line)
    assert "HOME=/home/app" in bake
    assert "--reuid=10001" in bake


def test_the_image_creates_the_home_the_entrypoint_points_to():
    useradd = next(line for line in _lines("Dockerfile.render") if "useradd" in line)
    assert "--create-home" in useradd and "app" in useradd
