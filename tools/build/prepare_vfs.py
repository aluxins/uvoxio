#!/usr/bin/env python3
from pathlib import Path
import argparse
import os
import shutil

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description="Prepare Uvoxio VFS source files")
    parser.add_argument("--board", default=os.environ.get("UVOXIO_BOARD"))
    parser.add_argument(
        "--mode",
        choices=("development", "production"),
        default=os.environ.get("UVOXIO_MODE", "development"),
    )
    args = parser.parse_args()
    if not args.board:
        parser.error("--board or UVOXIO_BOARD is required")

    source_dir = ROOT / "firmware" / "vfs"
    output_dir = Path(os.environ.get("BUILD_DIR", ROOT / "build" / args.board)) / "vfs"
    files = ("boot.py", "main.py") if args.mode == "development" else ("boot.py",)

    for name in files:
        source = source_dir / name
        if not source.is_file():
            raise FileNotFoundError(f"Required source not found: {source}")

    output_dir.mkdir(parents=True, exist_ok=True)
    for name in files:
        shutil.copy2(source_dir / name, output_dir / name)

    # Do not let a main.py left by an earlier development build enter a production image.
    if args.mode == "production":
        stale_main = output_dir / "main.py"
        if stale_main.exists():
            stale_main.unlink()

    print("VFS preparation completed.")
    print("Board:", args.board)
    print("Mode:", args.mode)
    print("Files:", ", ".join(files))
    print("Output:", output_dir)


if __name__ == "__main__":
    main()
