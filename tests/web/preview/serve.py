"""Serves the repository folder for the preview, with the right type for scripts.
    python tests/web/preview/serve.py      then open http://localhost:8765/tests/web/preview/preview.html
Local only (127.0.0.1). Nothing here talks to AWS."""

import http.server
import os
import sys
from pathlib import Path
from typing import ClassVar


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map: ClassVar[dict] = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                      ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".html": "text/html"}


if __name__ == "__main__":
    os.chdir(Path(__file__).resolve().parents[3])
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
