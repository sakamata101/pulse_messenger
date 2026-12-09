from __future__ import annotations

import logging
import queue
import socket
import threading
from collections.abc import Callable

from ..config import DEFAULT_TCP_PORT
from ..models.device import Device

from .protocol import ProtocolError, encode_frame, read_frame

log = logging.getLogger(__name__)

PayloadCallback = Callable[[dict], None]
DeliveryCallback = Callable[[str, str, bool], None]


class TCPMessenger:
    """Small TCP server plus on-demand point-to-point client connections."""

    def __init__(
        self,
        device_id: str,
        on_payload: PayloadCallback,
        on_delivery: DeliveryCallback | None = None,
    ) -> None:
        self.device_id = device_id
        self.on_payload = on_payload
        self.on_delivery = on_delivery
        self.port = DEFAULT_TCP_PORT
        self._stop = threading.Event()
        self._server_socket: socket.socket | None = None
        self._accept_thread = threading.Thread(target=self._accept_loop, name="pulse-tcp-accept", daemon=True)
        self._send_queue: queue.Queue[tuple[Device, dict] | None] = queue.Queue()
        self._send_thread = threading.Thread(target=self._send_loop, name="pulse-tcp-send", daemon=True)
        self._connections: dict[str, socket.socket] = {}
        self._write_locks: dict[str, threading.Lock] = {}
        self._connections_lock = threading.Lock()
        self._reader_threads: list[threading.Thread] = []

    def start(self) -> int:
        """Start the TCP listener and sender threads, returning the bound port."""
        try:
            self._server_socket = self._bind(DEFAULT_TCP_PORT)
            self.port = DEFAULT_TCP_PORT
        except OSError:
            self._server_socket = self._bind(0)
            self.port = int(self._server_socket.getsockname()[1])
            log.warning("TCP port %s unavailable; using ephemeral port %s", DEFAULT_TCP_PORT, self.port)
        self._accept_thread.start()
        self._send_thread.start()
        log.info("TCP messaging listening on port %s", self.port)
        return self.port

    def stop(self) -> None:
        """Close sockets, stop worker threads, and release queued sends."""
        self._stop.set()
        if self._server_socket is not None:
            try:
                self._server_socket.close()
            except OSError:
                pass
        with self._connections_lock:
            connections = list(self._connections.values())
            self._connections.clear()
            self._write_locks.clear()
        for conn in connections:
            try:
                conn.close()
            except OSError:
                pass
        self._send_queue.put(None)
        self._accept_thread.join(timeout=1.0)
        self._send_thread.join(timeout=1.0)

    def send(self, device: Device, payload: dict) -> bool:
        """Queue a JSON payload without blocking the GUI thread."""
        if self._stop.is_set():
            return False
        outbound = Device(
            device_id=device.device_id,
            username=device.username,
            hostname=device.hostname,
            ip=device.ip,
            port=device.port,
        )
        self._send_queue.put((outbound, dict(payload)))
        return True

    def _send_loop(self) -> None:
        while True:
            task = self._send_queue.get()
            if task is None:
                return
            if self._stop.is_set():
                continue
            device, payload = task
            payload.setdefault('from_id', self.device_id)
            success = False
            try:
                conn = self._connection_for(device)
                lock = self._write_locks[device.device_id]
                with lock:
                    conn.sendall(encode_frame(payload))
                success = True
            except (OSError, ProtocolError, KeyError) as exc:
                log.debug('Send to %s failed: %s', device.device_id, exc)
                self._drop_connection(device.device_id)
            if self.on_delivery and payload.get('type') == 'message' and payload.get('msg_id'):
                self.on_delivery(device.device_id, str(payload['msg_id']), success)

    def _bind(self, port: int) -> socket.socket:
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(('', port))
        server.listen(32)
        server.settimeout(0.8)
        return server

    def _connection_for(self, device: Device) -> socket.socket:
        with self._connections_lock:
            existing = self._connections.get(device.device_id)
            if existing is not None:
                return existing

        conn = socket.create_connection((device.ip, device.port), timeout=2.5)
        conn.settimeout(None)
        with self._connections_lock:
            self._connections[device.device_id] = conn
            self._write_locks[device.device_id] = threading.Lock()
        self._start_reader(conn, device.device_id)
        return conn

    def _accept_loop(self) -> None:
        server = self._server_socket
        if server is None:
            return
        while not self._stop.is_set():
            try:
                conn, address = server.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            log.debug('Accepted TCP connection from %s', address)
            self._start_reader(conn, None)

    def _start_reader(self, conn: socket.socket, peer_id: str | None) -> None:
        thread = threading.Thread(
            target=self._reader_loop,
            args=(conn, peer_id),
            name='pulse-tcp-reader',
            daemon=True,
        )
        self._reader_threads.append(thread)
        thread.start()

    def _reader_loop(self, conn: socket.socket, peer_id: str | None) -> None:
        try:
            while not self._stop.is_set():
                payload = read_frame(conn)
                if not isinstance(payload.get('type'), str):
                    continue
                self.on_payload(payload)
        except (ConnectionError, OSError, ProtocolError) as exc:
            log.debug('TCP reader closed for %s: %s', peer_id or 'unknown peer', exc)
        finally:
            try:
                conn.close()
            except OSError:
                pass
            if peer_id:
                self._drop_connection(peer_id, conn)

    def _drop_connection(self, device_id: str, conn: socket.socket | None = None) -> None:
        with self._connections_lock:
            existing = self._connections.get(device_id)
            if existing is not None and (conn is None or conn is existing):
                self._connections.pop(device_id, None)
                self._write_locks.pop(device_id, None)