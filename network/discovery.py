from __future__ import annotations

import logging
import socket
import struct
import threading
import time 
from collections.abc import Callable

from ..config import (
    BROADCAST_ADRESS,
    MULTICAST_GROUP,
    HEARTBEAT_INTERVAL_SECONDS,
    PROTOCOL_VERSION,
    SOCKET_BUFFER_SIZE,
    UDP_DISCOVERY_PORT,
)
from ..models.device import Device
from ..utils.helpers import broadcast_addresses, local_ip

from .protocol import ProtocolError, dumps, loads

log = logging.getLogger(__name__)

class DiscoveryService:

    def __init__(
            self,
            device_id: str,
            username: str,
            hostname: str,
            tcp_port: int,
            on_device: Callable[[Device], None]
    ) -> None:
        self.device_id = device_id
        self.username = username
        self.hostname = hostname
        self.tcp_port = tcp_port
        self.on_device = on_device
        self._stop = threading.Event()
        self._state_lock = threading.Lock()
        self._socket: socket.socket | None = None
        self._recent_payloads: dict[tuple[str, str], float] = {}
        self._thread = threading.Thread(target=self._run, name='pulse-discovery', daemon=True)

    def start(self) -> None:
        self._thread.start()


    def stop(self) -> None:
        self._stop.set()
        if self._socket is not None:
            try:
                self._socket.close()
            except OSError:
                pass
            self._thread.join(timeout=1.5)
    def set_username(self, username: str) -> None:
        with self._state_lock:
            self.username = username
        self.broadcast_now()

    def set_tcp_port(self, port: int) -> None:
        with self._state_lock:
            self.tcp_port = port
        self.broadcast_now()

    def broadcast_now(self) -> None:
        self._send_datagram(self._heartbeat_payload())

    def scan_now(self) -> None:
        self._send_datagram(dumps({'type': 'scan', 'device_id': self.device_id, 'version': PROTOCOL_VERSION}))

    def _send_datagram(self, payload: bytes) -> None:
        sock = self._socket
        if sock is None:
            return
        destinations = {(MULTICAST_GROUP, UDP_DISCOVERY_PORT)}
        destinations.update((address, UDP_DISCOVERY_PORT) for address in broadcast_addresses())
        destinations.add((BROADCAST_ADRESS, UDP_DISCOVERY_PORT))
        for destination in destinations:
            try:
                sock.sendto(payload, destination)
            except OSError as exc:
                log.debug('Discovery announcement to %s failed: %s', destination[0], exc)

    def _heartbeat_payload(self) -> bytes:
        with self._state_lock:
            payload = {
                'type': 'heartbeat',
                'version': PROTOCOL_VERSION,
                'device_id':self.device_id,
                'username': self.username,
                'hostname': self.hostname,
                'ip': local_ip(),
                'port': self.tcp_port,
            }
        return dumps(payload)

    def _open_socket(self) -> socket.socket:
        """Create and configure the UDP discovery socket."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if hasattr(socket, "SO_REUSEPORT"):
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
            except OSError:
                pass
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_LOOP, 1)
        try:
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(local_ip()))
        except OSError:
            pass
        sock.bind(("", UDP_DISCOVERY_PORT))
        try:
            membership = struct.pack("4sl", socket.inet_aton(MULTICAST_GROUP), socket.INADDR_ANY)
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, membership)
        except OSError as exc:
            log.debug("Unable to join discovery multicast group: %s", exc)
        sock.settimeout(0.8)
        return sock

    def _run(self) -> None:
        """Discovery thread loop: send heartbeats and process incoming packets."""
        try:
            self._socket = self._open_socket()
        except OSError as exc:
            log.error("Unable to bind UDP discovery port %s: %s", UDP_DISCOVERY_PORT, exc)
            return

        log.info("Discovery service listening on UDP %s", UDP_DISCOVERY_PORT)
        next_heartbeat = 0.0
        while not self._stop.is_set():
            now = time.monotonic()
            if now >= next_heartbeat:
                self.broadcast_now()
                next_heartbeat = now + HEARTBEAT_INTERVAL_SECONDS

            try:
                data, address = self._socket.recvfrom(SOCKET_BUFFER_SIZE)
            except socket.timeout:
                continue
            except OSError:
                break

            try:
                payload = loads(data)
            except ProtocolError:
                continue
            if payload.get("device_id") == self.device_id:
                continue

            # Multicast and directed broadcast often deliver the same announcement twice.
            now = time.monotonic()
            dedupe_key = (str(payload.get("device_id", "")), str(payload.get("type", "")))
            if now - self._recent_payloads.get(dedupe_key, float("-inf")) < 1.0:
                continue
            self._recent_payloads[dedupe_key] = now
            if len(self._recent_payloads) > 128:
                cutoff = now - 10.0
                self._recent_payloads = {key: seen for key, seen in self._recent_payloads.items() if seen >= cutoff}

            if payload.get("type") == "scan":
                self.broadcast_now()
                continue
            if payload.get("type") != "heartbeat":
                continue

            try:
                device = Device.from_payload(payload)
            except (TypeError, ValueError):
                continue
            if not device.device_id or not device.port:
                continue
            # The packet source is the address the peer actually used on this LAN segment;
            # it is more trustworthy for routing replies than a self-reported payload field.
            device.ip = address[0] or device.ip
            device.touch()
            try:
                self.on_device(device)
            except Exception:
                log.exception("Discovery callback failed")
