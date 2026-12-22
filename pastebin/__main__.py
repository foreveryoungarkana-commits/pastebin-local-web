"""Entry point for `python -m pastebin`."""

from .server import main

if __name__ == "__main__":
    raise SystemExit(main())
