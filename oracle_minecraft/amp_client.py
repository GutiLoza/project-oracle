"""Persistent, bounded HTTP client for one verified CubeCoders AMP instance."""

import asyncio
import http.client
import json
import re
import socket
import ssl
import threading
import time
from urllib.parse import urlsplit
from uuid import UUID

from .amp import parse_chat_fields, parse_player_event
from .local_socket import require_private_socket


POLL_S = 0.5
REQUEST_S = 2.0
MAX_RESPONSE_BYTES = 524_288
SESSION_ID = re.compile(r"[a-zA-Z0-9._~-]{1,256}")


class AmpError(Exception):
    pass


def amp_origin(value):
    parts = urlsplit(value)
    if (
        parts.scheme not in ("https", "http")
        or not parts.hostname
        or parts.username is not None
        or parts.port == 0
        or parts.path not in ("", "/")
        or parts.query
        or parts.fragment
    ):
        raise ValueError("AMP URL must be an origin with no credentials or path")
    if parts.scheme == "http" and parts.hostname not in ("127.0.0.1", "::1"):
        raise ValueError("AMP requires HTTPS or a local loopback connection")
    return value.rstrip("/")


class _UnixHTTPConnection(http.client.HTTPConnection):
    def __init__(self, socket_path, host, port=None, timeout=REQUEST_S):
        super().__init__(host, port=port, timeout=timeout)
        self._socket_path = str(socket_path)

    def connect(self):
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        try:
            sock.connect(self._socket_path)
        except OSError:
            sock.close()
            raise
        self.sock = sock


class AmpClient:
    """Thread-safe persistent HTTP client for AMP Core API requests."""

    def __init__(self, origin, instance_id, socket_path=None):
        self.origin = amp_origin(origin)
        parts = urlsplit(self.origin)
        if socket_path and parts.hostname not in ("127.0.0.1", "::1"):
            raise ValueError("--amp-socket requires a numeric loopback AMP origin")
        self._scheme = parts.scheme
        self._host = parts.hostname
        self._port = parts.port
        self.socket_path = socket_path
        self.instance = f"/API/ADSModule/Servers/{UUID(str(instance_id))}" if instance_id else ""
        self.session = None
        self._lock = threading.Lock()
        self._conn = None

    def _new_connection(self, timeout):
        if self.socket_path:
            return _UnixHTTPConnection(self.socket_path, self._host, port=self._port, timeout=timeout)
        if self._scheme == "https":
            return http.client.HTTPSConnection(
                self._host, port=self._port, timeout=timeout, context=ssl.create_default_context()
            )
        return http.client.HTTPConnection(self._host, port=self._port, timeout=timeout)

    def _reset_connection(self):
        if self._conn is not None:
            try:
                self._conn.close()
            except OSError:
                pass
            self._conn = None

    def close(self):
        with self._lock:
            self._reset_connection()

    def post(self, method, data, *, instance, expires):
        if self.socket_path:
            try:
                require_private_socket(self.socket_path)
            except (OSError, ValueError) as error:
                raise AmpError("amp_socket_unavailable") from error
        url_path = (self.instance if instance else "") + "/API/Core/" + method
        with self._lock:
            remaining = min(REQUEST_S, expires - time.monotonic())
            if remaining <= 0.001:
                raise AmpError("request_deadline")
            headers = {"Content-Type": "application/json", "Accept": "application/json"}
            payload = data
            if self.session:
                headers["Authorization"] = "Bearer " + self.session
                payload = {**data, "SESSIONID": self.session}
            body_bytes = json.dumps(payload).encode("utf-8")
            deadline_mono = time.monotonic() + remaining
            if self._conn is None:
                self._conn = self._new_connection(remaining)
            else:
                self._conn.timeout = remaining
                if self._conn.sock is not None:
                    self._conn.sock.settimeout(remaining)
            try:
                self._conn.request("POST", url_path, body=body_bytes, headers=headers)
                time_left = deadline_mono - time.monotonic()
                if time_left <= 0:
                    raise TimeoutError
                if self._conn.sock is not None:
                    self._conn.sock.settimeout(time_left)
                response = self._conn.getresponse()
                status = response.status
                raw = response.read(MAX_RESPONSE_BYTES + 1)
                if len(raw) > MAX_RESPONSE_BYTES:
                    self._reset_connection()
                    raise AmpError("http_transport")
                if time.monotonic() > deadline_mono:
                    self._reset_connection()
                    raise AmpError("request_deadline")
                if response.will_close:
                    self._reset_connection()
            except (TimeoutError, socket.timeout) as error:
                self._reset_connection()
                raise AmpError("request_deadline") from error
            except (OSError, http.client.HTTPException) as error:
                self._reset_connection()
                raise AmpError("http_transport") from error

        if status in (401, 403):
            raise AmpError("amp_auth_or_permission")
        if status not in (200, 204):
            raise AmpError("amp_http_status")
        try:
            reply = json.loads(raw) if raw.strip() else None
        except (UnicodeError, ValueError, RecursionError) as error:
            raise AmpError("amp_invalid_response") from error
        if isinstance(reply, dict) and set(reply) == {"result"}:
            reply = reply["result"]
        if isinstance(reply, dict) and ("Title" in reply or reply.get("success") is False):
            raise AmpError("amp_request_rejected")
        return reply

    async def call(self, method, data, *, instance=True, deadline=None):
        # asyncio's loop deadline and time.monotonic may have different origins.
        if deadline is None:
            remaining = REQUEST_S
        else:
            remaining = deadline - asyncio.get_running_loop().time()
        return await asyncio.to_thread(
            self.post, method, data, instance=instance, expires=time.monotonic() + remaining,
        )

    async def login(self, username, token="", *, password=""):
        if bool(token) == bool(password):
            raise AmpError("exactly_one_amp_credential_required")
        result = await self.call("Login", {
            "username": username, "password": password, "token": token, "rememberMe": False,
        }, instance=False)
        if not isinstance(result, dict) or result.get("success") is not True:
            raise AmpError("amp_login_failed")
        session = result.get("sessionID")
        if not isinstance(session, str) or not SESSION_ID.fullmatch(session):
            raise AmpError("amp_invalid_session")
        self.session = session

    async def events(self, deadline=None, *, player_event_types=None):
        result = await self.call("GetUpdates", {}, deadline=deadline)
        if not isinstance(result, dict) or not isinstance(result.get("ConsoleEntries"), list):
            raise AmpError("amp_console_schema")
        for fields in result["ConsoleEntries"]:
            event = parse_chat_fields(fields)
            if event is None and player_event_types is not None:
                event = parse_player_event(fields, player_event_types)
            if event:
                yield event

    async def online_count(self, deadline):
        result = await self.call("GetStatus", {}, deadline=deadline)
        metrics = result.get("Metrics") if isinstance(result, dict) else None
        active = metrics.get("Active Users") if isinstance(metrics, dict) else None
        if not isinstance(active, dict):
            return None
        count, capacity = active.get("RawValue"), active.get("MaxValue")
        if (type(count) in (int, float) and type(capacity) in (int, float)
                and 0 < capacity < float("inf") and 0 <= count <= capacity and count == int(count)):
            return int(count)
        return None

    async def reply(self, payload, deadline):
        result = await self.call("SendConsoleMessage", payload, deadline=deadline)
        if result is not None:
            raise AmpError("amp_console_ack_schema")

    async def logout(self):
        if self.session:
            try:
                await self.call("Logout", {}, instance=False)
            finally:
                self.session = None
                self.close()
        else:
            self.close()
