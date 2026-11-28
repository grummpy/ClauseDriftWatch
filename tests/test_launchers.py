import os
import stat
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = "Clause Drift Watch"
PKG = "clausedriftwatch"


def test_launchers_exist_and_reference_entry_point():
    for name in (f"Launch {APP}.command", f"Launch {APP}.bat", "launch.sh", f"{PKG}.desktop"):
        path = ROOT / name
        assert path.is_file(), name
    for name in (f"Launch {APP}.command", f"Launch {APP}.bat", "launch.sh"):
        assert f"-m {PKG} serve" in (ROOT / name).read_text(), name


def test_unix_launchers_are_executable():
    for name in (f"Launch {APP}.command", "launch.sh"):
        mode = os.stat(ROOT / name).st_mode
        assert mode & stat.S_IXUSR, name


def test_icons_present():
    for name in ("icon.svg", "icon.png", "icon-1024.png", "icon.icns", "icon.ico"):
        assert (ROOT / "assets" / name).stat().st_size > 100, name
