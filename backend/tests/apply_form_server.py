"""Local form server for the adapter tests. It listens on 127.0.0.1 only.

It gives an invented form and records each request, so a test can count the received
applications and compare the received bytes. All pages are in fixtures/apply_forms/<system>/.
The default is the Greenhouse form.
"""
import re
import socketserver
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

FIXTURES = Path(__file__).parent / "fixtures" / "apply_forms" / "greenhouse"
FORM_PATH = "/acme-test/jobs/1234567"
_ERROR = '<div class="helper-text--error" role="alert">Enter a valid value.</div>'


def read_page(name: str, fixtures: Path = FIXTURES) -> str:
    return (fixtures / name).read_text(encoding="utf-8")


def parse_multipart(content_type: str, body: bytes) -> dict:
    """{"fields": {name: [value]}, "files": {name: (filename, type, bytes)}}. Exact bytes.
    An empty file input has no entry."""
    fields, files = {}, {}
    boundary = re.search(r"boundary=([^;]+)", content_type)
    if not boundary:
        return {"fields": fields, "files": files}
    for part in body.split(b"--" + boundary[1].strip('"').encode())[1:-1]:
        head, _, data = part[2:-2].partition(b"\r\n\r\n")
        header = head.decode("utf-8")
        name = re.search(r'\bname="([^"]*)"', header)[1]
        filename = re.search(r'\bfilename="([^"]*)"', header)
        if filename is None:
            fields.setdefault(name, []).append(data.decode("utf-8"))
        elif filename[1]:
            kind = re.search(r"Content-Type: (\S+)", header)
            files[name] = (filename[1], kind[1] if kind else "", data)
    return {"fields": fields, "files": files}


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def server_bind(self):
        """Without the name lookup of HTTPServer, which can take 30 seconds."""
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


class FormServer:
    """One invented site.

    on_post: "confirm", "reject" (field error), "error_500", "error_page" (no marked field),
    "drop" (no answer), "redirect_307" or "redirect_303" (to `redirect_to`).
    on_get: replies (status, location) for the first requests of the form.
    """

    def __init__(self, *, action="", extra="", description="", page=None, on_post="confirm",
                 redirect_to="", delay=0.0, fixtures=FIXTURES, form_path=FORM_PATH,
                 form_file="form.html", confirmation_file="confirmation.html",
                 on_get=()):
        self.fixtures, self.form_path = fixtures, form_path
        self.form_file, self.confirmation_file = form_file, confirmation_file
        self.on_post, self.redirect_to, self.delay = on_post, redirect_to, delay
        self.action, self.extra, self.description = action or form_path, extra, description
        self.page, self.on_get = page, list(on_get)
        self.requests = []  # (method, path with query, content type, body)
        self._httpd = _Server(("127.0.0.1", 0), self._handler())
        threading.Thread(target=self._httpd.serve_forever, args=(0.05,), daemon=True).start()

    @property
    def port(self) -> int:
        return self._httpd.server_address[1]

    def url(self, path: str = "", host: str = "127.0.0.1") -> str:
        return f"http://{host}:{self.port}{path or self.form_path}"

    @property
    def applications(self) -> list[dict]:
        """One entry for each POST that this site received."""
        return [parse_multipart(kind, body)
                for method, _, kind, body in list(self.requests) if method == "POST"]

    @property
    def received_data(self) -> list[tuple]:
        """The requests that carried data: a body or a query."""
        return [r for r in list(self.requests) if r[3] or urlsplit(r[1]).query]

    def close(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()

    def _form(self, error: bool = False) -> str:
        page = self.page or read_page(self.form_file, self.fixtures)
        page = (page.replace("{{action}}", self.action).replace("{{extra}}", self.extra)
                .replace("{{description}}", self.description))
        if error:
            page = page.replace('name="email" required>',
                                f'name="email" required aria-invalid="true">{_ERROR}')
        return page

    def _handler(self):
        site = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _record(self, body: bytes = b""):
                site.requests.append(
                    (self.command, self.path, self.headers.get("content-type", ""), body))

            def _send(self, status: int, page: str = "", location: str = ""):
                data = page.encode("utf-8")
                self.send_response(status)
                self.send_header("content-type", "text/html; charset=utf-8")
                self.send_header("content-length", str(len(data)))
                self.send_header("access-control-allow-origin", "*")
                if location:
                    self.send_header("location", location)
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                self._record()
                path = urlsplit(self.path).path
                if path == site.form_path and site.on_get:
                    status, location = site.on_get.pop(0)
                    self._send(status, location=location)
                elif path in (site.form_path, "/moved"):
                    self._send(200, site._form())
                elif path in (f"{site.form_path}/confirmation", "/collect"):
                    self._send(200, read_page(site.confirmation_file, site.fixtures))
                else:
                    self._send(404)

            def do_POST(self):
                self._record(self.rfile.read(int(self.headers.get("content-length", 0))))
                time.sleep(site.delay)
                if urlsplit(self.path).path == "/collect":
                    self._send(200, read_page(site.confirmation_file, site.fixtures))
                elif site.on_post == "confirm":
                    self._send(303, location=f"{site.form_path}/confirmation")
                elif site.on_post == "reject":
                    self._send(422, site._form(error=True))
                elif site.on_post == "error_500":
                    self._send(500, "<h1>Internal Server Error</h1>")
                elif site.on_post == "error_page":
                    self._send(200, "<h1>Something went wrong.</h1><p>Thank you.</p>")
                elif site.on_post == "drop":
                    self.close_connection = True
                else:
                    self._send(int(site.on_post.rsplit("_", 1)[1]), location=site.redirect_to)

        return Handler
