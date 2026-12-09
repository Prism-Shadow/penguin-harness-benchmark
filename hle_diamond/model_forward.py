"""Expose a mounted Unix socket to native HTTP clients inside a networkless container."""

import select
import socket
import socketserver

LOCAL_PORT = 4851
SOCKET_PATH = "/run/hle-model/model.sock"


class Forward(socketserver.BaseRequestHandler):
    def handle(self):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as peer:
            peer.connect(SOCKET_PATH)
            others = {self.request: peer, peer: self.request}
            try:
                while others:
                    ready, _, _ = select.select(list(others), [], [])
                    for source in ready:
                        data = source.recv(65536)
                        if data:
                            others[source].sendall(data)
                        else:
                            others.pop(source).shutdown(socket.SHUT_WR)
            except (BrokenPipeError, ConnectionResetError):
                pass


if __name__ == "__main__":
    with socketserver.ThreadingTCPServer(("127.0.0.1", LOCAL_PORT), Forward) as server:
        server.daemon_threads = True
        server.serve_forever()
