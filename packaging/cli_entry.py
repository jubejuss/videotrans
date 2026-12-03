"""PyInstalleri sisendpunkt: käsureatööriist (videotrans-cli), mida graafiline rakendus käivitab.

Otse käivitades leiab see samuti kaasapandud ffmpegi ja whisper.cpp.
"""
import sys

from videotrans import runtime
from videotrans.cli import main

if __name__ == "__main__":
    runtime.prepare_env()
    sys.exit(main())
