"""Optional encrypted WebSocket companion bridge for JARVIS Android.

Disabled by default. When enabled on Windows, serves an authenticated RFC 6455
WebSocket server (TLS `wss://` by default, using a self-signed certificate
generated with `cryptography`) and routes EVERY remote tool invocation strictly
through `core/tool_gateway.py` with `Caller(channel="mobile_bridge", ...)`.

Security invariants:
- Never bypasses or weakens `ToolGateway` risk tiers or Ask-First confirmations.
- Rejects unauthenticated upgrades (constant-time Bearer token verification).
- Refuses plaintext `ws://` on non-loopback hosts unless TLS is active.
- Android stays 100% standalone when this bridge is disabled or unreachable.
"""

from __future__ import annotations

import asyncio
import base64
import datetime
import hashlib
import hmac
import ipaddress
import json
import logging
import secrets
import ssl
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable

from core.tool_gateway import Answer, Caller, PENDING, Permit, ToolGateway

_LOGGER = logging.getLogger("jarvis.mobile_bridge")

_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
MAX_FRAME_BYTES = 65_536
MOBILE_BRIDGE_CHANNEL = "mobile_bridge"


@dataclass(frozen=True)
class BridgeConfig:
    enabled: bool = False
    host: str = "127.0.0.1"
    port: int = 8765
    token: str = ""
    tls: bool = True
    cert_dir: Path | None = None


def is_loopback_host(host: str) -> bool:
    clean = (host or "").strip().lower()
    if clean in {"localhost", "127.0.0.1", "::1"}:
        return True
    try:
        return ipaddress.ip_address(clean).is_loopback
    except ValueError:
        return False


def ensure_tls_certificate(cert_dir: Path, hostname: str = "jarvis-bridge.local") -> tuple[Path, Path]:
    """Generate or reuse a self-signed ECDSA P-256 TLS cert + key for `wss://`."""
    cert_dir.mkdir(parents=True, exist_ok=True)
    cert_path = cert_dir / "bridge_cert.pem"
    key_path = cert_dir / "bridge_key.pem"
    if cert_path.is_file() and key_path.is_file():
        return cert_path, key_path

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    key = ec.generate_private_key(ec.SECP256R1())
    now = datetime.datetime.now(datetime.timezone.utc)
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, hostname)])
    san_entries: list[x509.GeneralName] = [
        x509.DNSName("localhost"),
        x509.DNSName(hostname),
        x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
    ]
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=3650))
        .add_extension(x509.SubjectAlternativeName(san_entries), critical=False)
        .sign(key, hashes.SHA256())
    )
    key_bytes = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    cert_bytes = cert.public_bytes(serialization.Encoding.PEM)
    key_path.write_bytes(key_bytes)
    cert_path.write_bytes(cert_bytes)
    try:
        key_path.chmod(0o600)
    except OSError:
        pass
    return cert_path, key_path


def build_server_ssl_context(cert_path: Path, key_path: Path) -> ssl.SSLContext:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(certfile=str(cert_path), keyfile=str(key_path))
    return ctx


def _ws_accept_key(client_key: str) -> str:
    digest = hashlib.sha1((client_key.strip() + _WS_GUID).encode("ascii")).digest()
    return base64.b64encode(digest).decode("ascii")


def _encode_ws_frame(payload: bytes, opcode: int = 0x1) -> bytes:
    header = bytearray([0x80 | (opcode & 0x0F)])
    length = len(payload)
    if length < 126:
        header.append(length)
    elif length < 65_536:
        header.append(126)
        header.extend(struct.pack("!H", length))
    else:
        header.append(127)
        header.extend(struct.pack("!Q", length))
    return bytes(header) + payload


async def _read_ws_frame(reader: asyncio.StreamReader) -> tuple[int, bytes] | None:
    try:
        head = await reader.readexactly(2)
    except (asyncio.IncompleteReadError, ConnectionError):
        return None
    b1, b2 = head[0], head[1]
    opcode = b1 & 0x0F
    masked = bool(b2 & 0x80)
    length = b2 & 0x7F
    if length == 126:
        length = struct.unpack("!H", await reader.readexactly(2))[0]
    elif length == 127:
        length = struct.unpack("!Q", await reader.readexactly(8))[0]
    if length > MAX_FRAME_BYTES:
        raise ValueError("WebSocket frame exceeds maximum allowed size")
    mask_key = await reader.readexactly(4) if masked else b""
    data = await reader.readexactly(length) if length else b""
    if masked:
        data = bytes(b ^ mask_key[i % 4] for i, b in enumerate(data))
    return opcode, data


def dispatch_bridge_message(
    gateway: ToolGateway,
    message: dict[str, Any],
    *,
    device_id: str = "android",
    list_tools: Callable[[], Iterable[str]] | None = None,
    on_approved: Callable[[str, Any], None] | None = None,
) -> dict[str, Any]:
    """Process a single decoded JSON bridge frame strictly through `ToolGateway`."""
    req_id = str(message.get("id") or "")
    msg_type = str(message.get("type") or "").strip().lower()

    if msg_type == "ping":
        return {"id": req_id, "type": "pong", "desktop_online": True}

    if msg_type == "list_tools":
        names = sorted(str(n) for n in (list_tools() if list_tools else []))
        return {"id": req_id, "type": "tools", "tools": names}

    if msg_type != "tool_call":
        return {
            "id": req_id,
            "type": "error",
            "status": "invalid",
            "outcome": f"Unsupported message type: {msg_type or 'missing'}",
        }

    tool_name = str(message.get("name") or "").strip()
    args = message.get("args")
    if args is None:
        args = {}
    if not isinstance(args, dict):
        return {
            "id": req_id,
            "type": "tool_result",
            "status": "invalid",
            "outcome": "Tool arguments must be a JSON object.",
        }

    safe_device = "".join(ch for ch in str(device_id or "android") if ch.isalnum() or ch in "-_")[:32] or "android"
    caller = Caller(channel=MOBILE_BRIDGE_CHANNEL, session=f"mobile:{safe_device}")

    def _approved_cb(result: Any) -> None:
        if on_approved is not None:
            on_approved(req_id, result)

    decision = gateway.authorise(tool_name, args, caller, approved=_approved_cb)
    if isinstance(decision, Permit):
        try:
            result = gateway.execute(decision)
            return {
                "id": req_id,
                "type": "tool_result",
                "status": "ok",
                "outcome": str(result if result is not None else "Done."),
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "id": req_id,
                "type": "tool_result",
                "status": "error",
                "outcome": f"Tool '{tool_name}' failed: {type(exc).__name__}",
            }

    assert isinstance(decision, Answer)
    return {
        "id": req_id,
        "type": "tool_result",
        "status": PENDING if decision.status == PENDING else decision.status,
        "outcome": decision.text,
    }


class MobileBridgeServer:
    """Async RFC 6455 WebSocket server routing authenticated Android calls to `ToolGateway`."""

    def __init__(
        self,
        gateway: ToolGateway,
        config: BridgeConfig,
        *,
        list_tools: Callable[[], Iterable[str]] | None = None,
    ) -> None:
        self._gateway = gateway
        self._config = config
        self._list_tools = list_tools
        self._server: asyncio.AbstractServer | None = None
        self._bound_port: int | None = None

    @property
    def port(self) -> int | None:
        return self._bound_port

    async def start(self) -> int:
        if not self._config.token or len(self._config.token.strip()) < 16:
            raise ValueError("Mobile bridge requires a pairing token of at least 16 characters.")
        if not self._config.tls and not is_loopback_host(self._config.host):
            raise ValueError("Plaintext WebSocket bridge is only permitted on loopback hosts.")

        ssl_ctx: ssl.SSLContext | None = None
        if self._config.tls:
            cert_dir = self._config.cert_dir
            if cert_dir is None:
                from core.runtime_paths import PATHS

                cert_dir = PATHS.config_dir / "mobile_bridge"
            cert_path, key_path = ensure_tls_certificate(cert_dir)
            ssl_ctx = build_server_ssl_context(cert_path, key_path)

        self._server = await asyncio.start_server(
            self._handle_client,
            host=self._config.host,
            port=self._config.port,
            ssl=ssl_ctx,
        )
        sock = self._server.sockets[0]
        self._bound_port = int(sock.getsockname()[1])
        return self._bound_port

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None
            self._bound_port = None

    def _token_matches(self, candidate: str) -> bool:
        expected = self._config.token.strip()
        if not expected or not candidate:
            return False
        return hmac.compare_digest(expected, candidate.strip())

    async def _handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        loop = asyncio.get_running_loop()
        try:
            raw_headers = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=10.0)
        except Exception:
            writer.close()
            await writer.wait_closed()
            return

        lines = raw_headers.decode("iso-8859-1", errors="replace").split("\r\n")
        headers: dict[str, str] = {}
        for line in lines[1:]:
            if ":" in line:
                k, v = line.split(":", 1)
                headers[k.strip().lower()] = v.strip()

        ws_key = headers.get("sec-websocket-key", "")
        auth = headers.get("authorization", "")
        bearer = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
        if not ws_key or not self._token_matches(bearer):
            writer.write(
                b"HTTP/1.1 401 Unauthorized\r\n"
                b"Connection: close\r\n"
                b"Content-Length: 0\r\n\r\n"
            )
            await writer.drain()
            writer.close()
            await writer.wait_closed()
            return

        accept = _ws_accept_key(ws_key)
        writer.write(
            (
                "HTTP/1.1 101 Switching Protocols\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
            ).encode("ascii")
        )
        await writer.drain()

        device_id = headers.get("x-jarvis-device", "android")

        def send_approved(req_id: str, result: Any) -> None:
            payload = json.dumps(
                {
                    "id": req_id,
                    "type": "tool_approved",
                    "outcome": str(result if result is not None else "Done."),
                }
            ).encode("utf-8")

            async def _push() -> None:
                if not writer.is_closing():
                    writer.write(_encode_ws_frame(payload, opcode=0x1))
                    await writer.drain()

            loop.call_soon_threadsafe(asyncio.create_task, _push())

        try:
            while True:
                frame = await _read_ws_frame(reader)
                if frame is None:
                    break
                opcode, data = frame
                if opcode == 0x8:  # Close
                    writer.write(_encode_ws_frame(b"", opcode=0x8))
                    await writer.drain()
                    break
                if opcode == 0x9:  # Ping
                    writer.write(_encode_ws_frame(data, opcode=0xA))
                    await writer.drain()
                    continue
                if opcode != 0x1:
                    continue
                try:
                    msg = json.loads(data.decode("utf-8"))
                    if not isinstance(msg, dict):
                        raise ValueError("JSON message must be an object")
                except Exception:
                    reply = {"id": "", "type": "error", "status": "invalid", "outcome": "Malformed JSON frame."}
                else:
                    reply = dispatch_bridge_message(
                        self._gateway,
                        msg,
                        device_id=device_id,
                        list_tools=self._list_tools,
                        on_approved=send_approved,
                    )
                writer.write(_encode_ws_frame(json.dumps(reply).encode("utf-8"), opcode=0x1))
                await writer.drain()
        except Exception as exc:  # noqa: BLE001
            _LOGGER.debug("Mobile bridge client closed: %s", type(exc).__name__)
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass


def generate_pairing_token() -> str:
    return secrets.token_urlsafe(32)


DEFAULT_MOBILE_BRIDGE_HOST = "127.0.0.1"
DEFAULT_MOBILE_BRIDGE_PORT = 8765
MOBILE_BRIDGE_PORT_MIN = 1024
MOBILE_BRIDGE_PORT_MAX = 65535


def get_mobile_bridge_config() -> dict:
    """Return optional encrypted Windows companion bridge settings (disabled by default)."""
    from core import config_secrets
    from memory import config_manager

    raw = config_manager.load_api_keys().get("mobile_bridge")
    section = raw if isinstance(raw, dict) else {}
    enabled = section.get("enabled") is True
    host = str(section.get("host") or DEFAULT_MOBILE_BRIDGE_HOST).strip() or DEFAULT_MOBILE_BRIDGE_HOST
    raw_port = section.get("port", DEFAULT_MOBILE_BRIDGE_PORT)
    if isinstance(raw_port, bool) or not isinstance(raw_port, int):
        port = DEFAULT_MOBILE_BRIDGE_PORT
    else:
        port = max(MOBILE_BRIDGE_PORT_MIN, min(MOBILE_BRIDGE_PORT_MAX, raw_port))
    tls = section.get("tls", True) is not False
    token = str(section.get("token") or "").strip()
    if token and config_secrets.is_sealed(token):
        token = config_secrets.open_value("mobile_bridge_token", token)
    return {
        "enabled": enabled,
        "host": host,
        "port": port,
        "tls": tls,
        "token": token,
    }


def save_mobile_bridge_config(
    *,
    enabled: bool | None = None,
    host: str | None = None,
    port: int | None = None,
    tls: bool | None = None,
    token: str | None = None,
) -> dict:
    """Persist validated Windows companion bridge settings."""
    from core import config_secrets
    from memory import config_manager

    current = get_mobile_bridge_config()
    if enabled is not None:
        current["enabled"] = bool(enabled)
    if host is not None:
        clean_host = str(host).strip()
        if not clean_host:
            raise ValueError("mobile_bridge host must not be empty")
        current["host"] = clean_host
    if port is not None:
        if isinstance(port, bool) or not isinstance(port, int) or not (MOBILE_BRIDGE_PORT_MIN <= port <= MOBILE_BRIDGE_PORT_MAX):
            raise ValueError(
                f"mobile_bridge port must be between {MOBILE_BRIDGE_PORT_MIN} and {MOBILE_BRIDGE_PORT_MAX}"
            )
        current["port"] = port
    if tls is not None:
        current["tls"] = bool(tls)
    if token is not None:
        current["token"] = str(token).strip()

    stored = dict(current)
    if stored["token"]:
        stored["token"] = config_secrets.seal("mobile_bridge_token", stored["token"])
    config_manager._patch_config(mobile_bridge=stored)
    return current


def rotate_mobile_bridge_token() -> str:
    """Generate and persist a fresh 256-bit pairing token for the mobile bridge."""
    token = generate_pairing_token()
    save_mobile_bridge_config(token=token)
    return token
