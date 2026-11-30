"""Linux socket ownership gate for the launched simulator instance."""

import math
import os
from pathlib import Path
from time import monotonic

from pymavlink import mavutil


def sitl_owns(port, executable, pid):
    """Linux UDP socket inode must belong to the configured simulator binary."""
    try:
        sockets = {
            "socket:[" + row[9] + "]"
            for line in Path("/proc/net/udp").read_text().splitlines()[1:]
            if (row := line.split()) and int(row[1].split(":")[1], 16) == port
        }
        proc = Path("/proc") / str(pid)
        if (proc / "exe").resolve(strict=True) == executable:
            for fd in (proc / "fd").iterdir():
                try:
                    if os.readlink(fd) in sockets:
                        return True
                except FileNotFoundError:
                    continue
    except OSError:
        pass
    return False


class LocalSITL(mavutil.mavudp):
    def __init__(self, executable, pid):
        super().__init__("127.0.0.1:14540", source_system=245, source_component=191)
        self.executable = executable
        self.pid = pid
        self.checked = -math.inf

    def recv(self, n=None):
        try:
            data, peer = self.port.recvfrom(65535)
        except BlockingIOError:
            return b""
        now = monotonic()
        if peer != self.last_address or now - self.checked >= 1:
            if peer[0] != "127.0.0.1" or not sitl_owns(
                peer[1], self.executable, self.pid
            ):
                return b""
            self.last_address = peer
            self.checked = now
            self.clients = {peer}
        return data
