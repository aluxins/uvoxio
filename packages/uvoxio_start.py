"""Frozen Uvoxio application entry point used by production firmware."""
import gc
import asyncio

from example_app.main import main


gc.collect()

print("uVoxio: starting application")

asyncio.run(main())
