"""Local preview matching the public site's extensionless URLs."""
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class Preview(SimpleHTTPRequestHandler):
    def translate_path(self, url):
        path = super().translate_path(url)
        if Path(path + ".html").is_file():
            return path + ".html"
        return path

    def list_directory(self, path):
        self.send_error(404)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    handler = partial(Preview, directory=str(Path(__file__).resolve().parent / "dist"))
    with ThreadingHTTPServer(("127.0.0.1", port), handler) as server:
        print(f"Website preview at http://127.0.0.1:{port}/", flush=True)
        server.serve_forever()
