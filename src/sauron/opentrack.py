"""OpenTrack "UDP over network" input: 6 little-endian doubles.

Order: x, y, z (cm), yaw, pitch, roll (degrees). Default port 4242.
"""

from __future__ import annotations

import socket
import struct

_PACKET = struct.Struct("<6d")


class OpenTrackSender:
    def __init__(self, host: str, port: int) -> None:
        self.addr = (host, port)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def send(self, x: float, y: float, z: float, yaw: float, pitch: float, roll: float) -> None:
        try:
            self.sock.sendto(_PACKET.pack(x, y, z, yaw, pitch, roll), self.addr)
        except OSError:
            # OpenTrack not running yet / port unreachable: UDP is fire-and-forget, keep going.
            pass

    def close(self) -> None:
        self.sock.close()
