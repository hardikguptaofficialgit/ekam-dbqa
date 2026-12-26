"""Serve the demo page on 127.0.0.1:8100 so the recording has a real origin."""
import http.server
import os
import socketserver

PORT = 8100
os.chdir(os.path.dirname(os.path.abspath(__file__)))


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True


if __name__ == "__main__":
    with Server(("127.0.0.1", PORT), Handler) as httpd:
        print("demo page on http://127.0.0.1:%d/demo.html" % PORT, flush=True)
        httpd.serve_forever()
