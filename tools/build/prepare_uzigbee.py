#!/usr/bin/env python3
"""Apply/remove the minimal uZigbee integration patches in MicroPython v1.29.x.

The script deliberately patches only the ESP32 CMake component list, the
Green Power linker workaround, and the ESP-IDF component manifest. It never
copies a complete vendor override over the MicroPython checkout.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys

ZIGBEE_COMPONENTS = (
    "espressif__esp-zigbee-lib",
    "espressif__esp-zboss-lib",
)
MANIFEST_BEGIN = "  # UVOXIO_ZIGBEE_DEPENDENCIES_BEGIN"
MANIFEST_END = "  # UVOXIO_ZIGBEE_DEPENDENCIES_END"


def patch_esp32_common(path: Path) -> None:
    if not path.is_file():
        raise FileNotFoundError(f"MicroPython ESP32 CMake file not found: {path}")

    text = path.read_text(encoding="utf-8")
    components_missing = [name for name in ZIGBEE_COMPONENTS if name not in text]
    coex_missing = "esp_coex" not in text
    linker_missing = "zb_zcl_green_power_cluster_handler" not in text

    if not components_missing and not coex_missing and not linker_missing:
        print(f"uZigbee CMake integration already present: {path}")
        return

    if components_missing or coex_missing:
        marker = "# Provide the default LD fragment if not set"
        if marker not in text:
            raise RuntimeError(
                f"Cannot safely patch {path}: expected insertion point not found: {marker!r}"
            )
        component_lines = []
        if coex_missing:
            component_lines.append("        esp_coex")
        component_lines.extend(f"        {name}" for name in components_missing)
        block = (
            "if(CONFIG_ZB_ENABLED)\n"
            "    # Optional uZigbee ESP32-C6 components.\n"
            "    list(APPEND IDF_COMPONENTS\n"
            + "\n".join(component_lines) + "\n"
            "    )\n"
            "endif()\n\n"
        )
        text = text.replace(marker, block + marker, 1)

    if linker_missing:
        anchor = "target_link_libraries(${MICROPY_TARGET} usermod)"
        if anchor not in text:
            raise RuntimeError(
                f"Cannot safely patch {path}: expected linker insertion point not found."
            )
        block = (
            "\n\n"
            "if(CONFIG_ZB_ENABLED AND CONFIG_ZB_ZCZR AND CONFIG_ZB_GP_ENABLED)\n"
            "    # Keep the Green Power handler reachable from the Zigbee SDK archive.\n"
            "    target_link_options(${MICROPY_TARGET} PUBLIC\n"
            "        -Wl,--undefined=zb_zcl_green_power_cluster_handler\n"
            "    )\n"
            "endif()\n"
        )
        text = text.replace(anchor, anchor + block, 1)

    path.write_text(text, encoding="utf-8")
    print(f"uZigbee CMake integration applied: {path}")


def patch_idf_manifest(path: Path, enable: bool) -> None:
    if not path.exists():
        if not enable:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            "dependencies:\n"
            '  espressif/mdns: "~1.1.0"\n'
            "  idf:\n"
            '    version: ">=5.2.0"\n',
            encoding="utf-8",
        )

    text = path.read_text(encoding="utf-8")

    # Remove only a block managed by this script. Existing user/upstream
    # dependency declarations are deliberately preserved.
    if not enable:
        if MANIFEST_BEGIN in text and MANIFEST_END in text:
            start = text.index(MANIFEST_BEGIN)
            end = text.index(MANIFEST_END, start) + len(MANIFEST_END)
            text = text[:start] + text[end:]
            text = re.sub(r"\n{3,}", "\n\n", text)
            path.write_text(text, encoding="utf-8")
            print(f"Removed managed uZigbee IDF dependencies: {path}")
        else:
            print(f"No managed uZigbee IDF dependency block to remove: {path}")
        return

    # The YAML dependency keys use the registry spelling with a slash.
    missing = []
    if "espressif/esp-zigbee-lib:" not in text:
        missing.append("esp-zigbee-lib")
    if "espressif/esp-zboss-lib:" not in text:
        missing.append("esp-zboss-lib")

    if not missing:
        print(f"uZigbee IDF dependencies already present: {path}")
        return

    if MANIFEST_BEGIN in text or MANIFEST_END in text:
        raise RuntimeError(f"Incomplete managed dependency markers in {path}")

    anchor = re.search(r"(?m)^  idf:\s*$", text)
    if not anchor:
        raise RuntimeError(
            f"Cannot safely add Zigbee dependencies to {path}: "
            "expected the '  idf:' dependency entry was not found."
        )

    entries = []
    if "esp-zigbee-lib" in missing:
        entries.extend([
            "  espressif/esp-zigbee-lib:",
            '    version: "~1.6.0"',
            "    rules:",
            '      - if: "target in [esp32c6]"',
        ])
    if "esp-zboss-lib" in missing:
        entries.extend([
            "  espressif/esp-zboss-lib:",
            '    version: "~1.6.0"',
            "    rules:",
            '      - if: "target in [esp32c6]"',
        ])

    block = MANIFEST_BEGIN + "\n" + "\n".join(entries) + "\n" + MANIFEST_END + "\n"
    text = text[:anchor.start()] + block + text[anchor.start():]
    path.write_text(text, encoding="utf-8")
    print(f"uZigbee IDF dependencies added: {path}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--enable", action="store_true")
    mode.add_argument("--disable", action="store_true")
    parser.add_argument("--micropython-dir", type=Path, required=True)
    args = parser.parse_args()

    mpy = args.micropython_dir.resolve()
    esp32_common = mpy / "ports/esp32/esp32_common.cmake"
    idf_manifest = mpy / "ports/esp32/main/idf_component.yml"

    if args.enable:
        patch_esp32_common(esp32_common)
        patch_idf_manifest(idf_manifest, enable=True)
    else:
        patch_idf_manifest(idf_manifest, enable=False)
        # CMake additions are guarded by CONFIG_ZB_ENABLED and are harmless
        # for ordinary builds. Keep them to avoid repeatedly editing upstream.
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
