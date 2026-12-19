#!/usr/bin/env python3
"""Apply/revert the small Uvoxio startup patch in MicroPython's ESP32 main.c."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

ORIGINAL_BLOCK = '''    if (pyexec_mode_kind == PYEXEC_MODE_FRIENDLY_REPL && ret != 0) {
        int ret = pyexec_file_if_exists("main.py");
        if (ret & PYEXEC_FORCED_EXIT) {
            goto soft_reset_exit;
        }
    }'''

PRODUCTION_BLOCK = '''    if (pyexec_mode_kind == PYEXEC_MODE_FRIENDLY_REPL && ret != 0) {
        int ret = pyexec_frozen_module("uvoxio_start.py", false);
        if (ret & PYEXEC_FORCED_EXIT) {
            goto soft_reset_exit;
        }
    }'''


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("development", "production"), required=True)
    parser.add_argument("--source", type=Path, required=True, help="MicroPython ports/esp32/main.c")
    parser.add_argument("--backup", type=Path, required=True, help="Path for the pristine main.c backup")
    return parser.parse_args()


def main():
    args = parse_args()
    source = args.source.resolve()
    backup = args.backup.resolve()

    if not source.is_file():
        raise FileNotFoundError(f"MicroPython main.c not found: {source}")

    current = source.read_text(encoding="utf-8")
    backup.parent.mkdir(parents=True, exist_ok=True)

    if args.mode == "production":
        if PRODUCTION_BLOCK in current:
            if not backup.is_file() or ORIGINAL_BLOCK not in backup.read_text(encoding="utf-8"):
                raise RuntimeError(
                    "main.c already contains the production startup block, but a valid "
                    f"restore backup is missing: {backup}"
                )
            print("MicroPython startup patch already applied.")
            return
        if ORIGINAL_BLOCK not in current:
            if backup.is_file() and current == backup.read_text(encoding="utf-8"):
                pass
            else:
                raise RuntimeError(
                    "Cannot safely patch main.c: expected upstream startup block was not found. "
                    "No source changes were made. Check the MicroPython version or inspect the file."
                )
        else:
            if backup.exists():
                pristine = backup.read_text(encoding="utf-8")
                if pristine != current:
                    raise RuntimeError(
                        f"Backup already exists but differs from current main.c: {backup}. "
                        "Refusing to overwrite it; inspect the backup before proceeding."
                    )
            else:
                backup.write_text(current, encoding="utf-8")

        patched = current.replace(ORIGINAL_BLOCK, PRODUCTION_BLOCK, 1)
        if patched == current and PRODUCTION_BLOCK not in current:
            # This can only happen if the source matched the backup but had an unexpected block.
            raise RuntimeError("Patch was not applied; main.c remains unchanged.")
        source.write_text(patched, encoding="utf-8")
        print(f"Production startup patch applied: {source}")
        return

    # Development mode: restore only if our production replacement is present.
    if PRODUCTION_BLOCK in current:
        if not backup.is_file():
            raise RuntimeError(f"Cannot restore development startup: backup is missing: {backup}")
        pristine = backup.read_text(encoding="utf-8")
        if ORIGINAL_BLOCK not in pristine:
            raise RuntimeError(f"Backup does not contain the expected upstream block: {backup}")
        source.write_text(pristine, encoding="utf-8")
        print(f"Development startup restored: {source}")
    elif ORIGINAL_BLOCK in current:
        # Keep the restore point synchronized when the upstream main.c changes.
        backup.write_text(current, encoding="utf-8")
        print("MicroPython already has the standard development startup.")
    else:
        raise RuntimeError(
            "Cannot safely restore main.c: neither the Uvoxio production block nor the "
            "expected development block was found. No source changes were made."
        )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
