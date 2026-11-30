import os
import socket
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src/drone_control"))
from drone_control.transport import LocalSITL, sitl_owns


class TransportTests(unittest.TestCase):
    def test_loopback_ownership_gate(self):
        # Exercise the actual UDP decoder on an ephemeral port, independent of SITL.
        from pymavlink import mavutil

        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:

            class Ephemeral(LocalSITL):
                def __init__(self):
                    mavutil.mavudp.__init__(self, "127.0.0.1:0")
                    self.executable = Path(sys.executable)
                    self.pid = os.getpid()
                    self.checked = float("-inf")

            link = Ephemeral()
            self.addCleanup(link.close)
            target = link.port.getsockname()
            msg = link.mav.heartbeat_encode(2, 12, 0, 0, 3)
            packet = msg.pack(link.mav)
            with patch("drone_control.transport.sitl_owns", return_value=False):
                sender.sendto(packet, target)
                self.assertIsNone(link.recv_msg())
                self.assertFalse(link.clients)
            with patch("drone_control.transport.sitl_owns", return_value=True):
                sender.sendto(packet, target)
                self.assertEqual(link.recv_msg().get_type(), "HEARTBEAT")
                self.assertEqual(link.clients, {link.last_address})
            link.mav.heartbeat_send(6, 8, 0, 0, 4)
            sender.settimeout(1)
            self.assertTrue(sender.recv(1024))

    @unittest.skipUnless(
        sys.platform.startswith("linux"), "Linux procfs socket ownership"
    )
    def test_kernel_socket_owner(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
            self.assertTrue(
                sitl_owns(port, Path(sys.executable).resolve(), os.getpid())
            )
            self.assertFalse(sitl_owns(port, Path("/no/such/px4"), os.getpid()))
