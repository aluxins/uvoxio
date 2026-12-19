# Running on Standard MicroPython Firmware

Uvoxio can run not only on a custom-built Uvoxio firmware image, but also on standard MicroPython firmware, provided that the target board and required components are supported by the installed firmware.

In this setup, the framework and application packages are copied to the device filesystem.

## File Layout

Place `boot.py`, `main.py`, and the packages as follows:

```text
/
├── boot.py
├── main.py
└── lib/
    ├── uvoxio/
    │   ├── __init__.py
    │   ├── core/
    │   └── ...
    └── example_app/
        ├── __init__.py
        ├── app/
        └── ...
```

File locations in the repository:

| Device path         | Project source          |
|---------------------|-------------------------|
| `/boot.py`          | `firmware/vfs/boot.py`  |
| `/main.py`          | `firmware/vfs/main.py`  |
| `/lib/uvoxio/`      | `packages/uvoxio/`      |
| `/lib/example_app/` | `packages/example_app/` |

## Entry Point

Minimal `main.py`:

```python
import asyncio

from example_app.main import main

asyncio.run(main())
```

## Static Web Assets

Standard MicroPython firmware does not include a dedicated Uvoxio ROMFS partition. Therefore, application assets must be copied to the filesystem, for example:

```text
/lib/example_app/web/html/
```

In Uvoxio firmware, the same assets are packaged into ROMFS and are available at `/rom`. The application resolves the path so that WebService receives an existing asset directory regardless of the launch method.

See the [web assets documentation](services/web.md).

## Difference from Uvoxio Firmware

With standard firmware, packages are loaded from the device filesystem. In Uvoxio firmware, packages are included as frozen modules, while static web assets are stored in ROMFS.

Uvoxio firmware setup and build instructions are provided in [BUILD.md](../BUILD.md).
