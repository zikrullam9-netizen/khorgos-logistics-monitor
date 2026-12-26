from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from app.notifier import ensure_icon_files

ROOT = Path(__file__).resolve().parent


def build_one(name: str, entry: str, icon_path: Path) -> None:
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        f"--icon={icon_path}",
        "--add-data=app/static;app/static",
        "--collect-all=webview",
        "--collect-all=clr_loader",
        "--collect-all=pythonnet",
        "--collect-all=pystray",
        "--collect-all=winotify",
        "--collect-all=qrcode",
        "--hidden-import=uvicorn.logging",
        "--hidden-import=uvicorn.loops",
        "--hidden-import=uvicorn.loops.auto",
        "--hidden-import=uvicorn.protocols",
        "--hidden-import=uvicorn.protocols.http",
        "--hidden-import=uvicorn.protocols.http.auto",
        "--hidden-import=uvicorn.protocols.http.h11_impl",
        "--hidden-import=uvicorn.lifespan",
        "--hidden-import=uvicorn.lifespan.on",
        "--name",
        name,
        entry,
    ]
    print(f"=== Building {name}.exe ===")
    subprocess.run(cmd, cwd=str(ROOT), check=True)


def main() -> None:
    _, ico_path = ensure_icon_files()
    build_one("霍尔果斯物流监控_国内特供版", "entry_cn.py", ico_path)
    build_one("霍尔果斯物流监控_全球版", "entry_global.py", ico_path)
    build_one("霍尔果斯物流监控_云端接入版", "entry_cloud_client.py", ico_path)
    dist = ROOT / "dist"
    print("\n=== Build Complete ===")
    for p in sorted(dist.glob("*.exe")):
        print(f"  {p.name}  ({p.stat().st_size / (1024 * 1024):.1f} MB)  ->  {p}")


if __name__ == "__main__":
    main()
