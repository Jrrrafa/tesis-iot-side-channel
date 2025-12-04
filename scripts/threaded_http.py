# threaded_http.py
import http.server
import socketserver

class ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True

PORT = 8080
Handler = http.server.SimpleHTTPRequestHandler

httpd = ThreadingHTTPServer(("", PORT), Handler)
print("Threaded HTTP server listening on", PORT)
httpd.serve_forever()