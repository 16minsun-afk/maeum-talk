"""요청이 API에 닿기 전에 거치는 검문소(미들웨어).

상담 내용은 민감하므로 "이 컴퓨터의 이 화면에서 온 요청"만 받도록 좁혀 둡니다.

- LocalOnlyMiddleware       : 다른 웹사이트가 사용자의 브라우저를 이용해 이 서버를 몰래 부르지 못하게 합니다.
- SecurityHeadersMiddleware : 브라우저가 응답을 디스크에 저장(캐시)하지 않게 하고, 화면이 외부로
                              자료를 보내지 못하게 하는 머리말(헤더)을 붙입니다.

(지나치게 큰 요청을 막는 일은 FastAPI의 `max_body_size` 설정이 맡습니다. `main.py` 참고)
"""

import json

from starlette.types import ASGIApp, Message, Receive, Scope, Send

_UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

# 화면(HTML)에 붙이는 규칙: 같은 주소에서 온 스크립트·요청만 허용합니다. 외부 주소로는 아무것도 보낼 수 없습니다.
_CONTENT_SECURITY_POLICY = (
    "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
    "connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
)


async def _send_json(send: Send, status: int, detail: str) -> None:
    body = json.dumps({"detail": detail}, ensure_ascii=False).encode("utf-8")
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/json; charset=utf-8"),
                (b"content-length", str(len(body)).encode("ascii")),
                (b"cache-control", b"no-store"),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


def _header(scope: Scope, name: bytes) -> str | None:
    for key, value in scope.get("headers", []):
        if key == name:
            return value.decode("latin-1")
    return None


def _host_without_port(host: str) -> str:
    host = host.strip().lower()
    if host.startswith("["):  # IPv6: "[::1]:8000"
        return host[: host.find("]") + 1]
    return host.split(":", 1)[0]


class LocalOnlyMiddleware:
    def __init__(self, app: ASGIApp, *, allowed_hosts: list[str], allowed_origins: list[str]) -> None:
        self.app = app
        self.allowed_hosts = {host.lower() for host in allowed_hosts}
        self.allowed_origins = {origin.lower().rstrip("/") for origin in allowed_origins}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # ① 주소창의 호스트가 이 컴퓨터(localhost)인지 확인합니다(DNS 리바인딩 공격 방지).
        host = _header(scope, b"host")
        if host is None or _host_without_port(host) not in self.allowed_hosts:
            await _send_json(send, 400, "이 컴퓨터(localhost)에서만 접속할 수 있습니다.")
            return

        # ② 내용을 바꾸는 요청(POST 등)은 우리 화면에서 보낸 것만 받습니다.
        if scope["method"] in _UNSAFE_METHODS:
            origin = _header(scope, b"origin")
            if origin is not None and origin.lower().rstrip("/") not in self.allowed_origins:
                await _send_json(send, 403, "허용되지 않은 곳에서 온 요청입니다.")
                return
            if _header(scope, b"sec-fetch-site") == "cross-site":
                await _send_json(send, 403, "허용되지 않은 곳에서 온 요청입니다.")
                return

        await self.app(scope, receive, send)


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        is_api = scope["path"].startswith("/api/")

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                present = {key.lower() for key, _ in headers}

                def add(name: bytes, value: str) -> None:
                    if name not in present:
                        headers.append((name, value.encode("latin-1")))

                add(b"x-content-type-options", "nosniff")
                add(b"referrer-policy", "no-referrer")
                add(b"x-frame-options", "DENY")
                if is_api:
                    # 대화가 담긴 응답을 브라우저가 디스크에 저장하지 않게 합니다.
                    add(b"cache-control", "no-store")
                else:
                    add(b"content-security-policy", _CONTENT_SECURITY_POLICY)
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_headers)
