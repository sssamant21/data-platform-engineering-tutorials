"""Read-only smart HTTP for one throwaway Git repository on the kind bridge."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os, subprocess, sys
from urllib.parse import urlsplit


class Git(BaseHTTPRequestHandler):
    def serve(self):
        url = urlsplit(self.path)
        if (self.command, url.path, url.query) not in [
            ("GET", "/lab.git/info/refs", "service=git-upload-pack"),
            ("POST", "/lab.git/git-upload-pack", ""),
        ]:
            return self.send_error(404)
        size = int(self.headers.get("Content-Length", "0"))
        if not 0 <= size <= 1048576:
            return self.send_error(413)
        response = subprocess.check_output(
            ["git", "http-backend"],
            input=self.rfile.read(size),
            timeout=15,
            env=dict(
                PATH=os.environ["PATH"],
                GIT_PROJECT_ROOT=sys.argv[2],
                GIT_HTTP_EXPORT_ALL="1",
                PATH_INFO=url.path,
                QUERY_STRING=url.query,
                REQUEST_METHOD=self.command,
                CONTENT_TYPE=self.headers.get("Content-Type", ""),
                CONTENT_LENGTH=str(size),
                REMOTE_ADDR=self.client_address[0],
            ),
        )
        head, body = response.split(b"\r\n\r\n", 1)
        self.send_response(200)
        for field in head.decode().splitlines():
            k, v = field.split(":", 1)
            self.send_header(k, v.strip())
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = serve


if __name__ == "__main__":
    ThreadingHTTPServer((sys.argv[1], 18080), Git).serve_forever()
