"""Small servers that behave like a Redis in trouble. The real one cannot be stopped by a test."""

import re
import socket
from contextlib import contextmanager
from threading import Thread

REFUSED = (
    b"-ERR max requests limit exceeded.\r\n"  # what Upstash says when the free limit is used up
)
HELLO = b"%1\r\n+proto\r\n:3\r\n"


class Failing:
    def __init__(self, refuses):
        self.refuses = refuses  # the commands that are refused. None: it never answers at all
        self.connections = 0
        self.asked = 0
        self.server = socket.create_server(("127.0.0.1", 0), backlog=200)
        self.address = f"redis://127.0.0.1:{self.server.getsockname()[1]}/0"
        Thread(target=self.accept, daemon=True).start()

    def accept(self):
        while True:
            try:
                connection, _ = self.server.accept()
            except OSError:
                return  # closed, the test has ended
            self.connections += 1
            Thread(target=self.serve, args=(connection,), daemon=True).start()

    def serve(self, connection):
        with connection:
            while True:
                try:
                    data = connection.recv(1_000_000)
                except OSError:
                    return
                if not data:
                    return
                for name in re.findall(rb"\*\d+\r\n\$\d+\r\n([A-Z]+)", data):
                    self.asked += 1
                    if self.refuses is None:
                        continue
                    if name.decode() in self.refuses or "everything" in self.refuses:
                        connection.sendall(REFUSED)
                    elif name == b"GET":
                        connection.sendall(b"_\r\n")  # there is no copy
                    else:
                        connection.sendall(HELLO if name == b"HELLO" else b"+OK\r\n")


@contextmanager
def failing_redis(refuses=None):
    failing = Failing(refuses)
    try:
        yield failing
    finally:
        failing.server.close()
