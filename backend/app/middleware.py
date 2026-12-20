"""요청이 API에 닿기 전에 거치는 검문소(미들웨어).

상담 내용은 민감하므로 "이 컴퓨터의 이 화면에서 온 요청"만 받도록 좁혀 둡니다.

- LocalOnlyMiddleware       : 다른 웹사이트가 사용자의 브라우저를 이용해 이 서버를 몰래 부르지 못하게 합니다.
- SecurityHeadersMiddleware : 브라우저가 응답을 디스크에 저장(캐시)하지 않게 하고, 화면이 외부로
                              자료를 보내지 못하게 하는 머리말(헤더)을 붙입니다.
                              여행 기능이 켜져 있으면 '지도 칸' 문서 하나에만 카카오 지도 서버를 허용합니다.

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

# 여행 탭의 '지도 칸'이 쓰는 문서. 카카오 지도 스크립트는 이 문서 안에서만 실행됩니다.
MAP_FRAME_PATH = "/travel-map.html"
# 지도 칸에만 붙이는 규칙(여행 기능이 켜져 있을 때만). 카카오 지도에 필요한 주소만 https 로 허용합니다.
# - dapi.kakao.com    : 지도 스크립트를 내려받는 곳(여기서 키와 등록한 주소를 확인합니다)
# - t1.kakaocdn.net   : 지도 스크립트 본체와 로고·아이콘
# - mts.kakaocdn.net  : 지도 그림(타일)
# connect-src 'none'  : 지도 칸은 스크립트로 어떤 서버에도 자료를 보낼 수 없습니다(우리 서버 포함).
# upgrade-insecure-requests : 지도 스크립트가 http 로 부르는 그림도 https 로 바꿔서 받습니다.
# frame-ancestors 'self' : 우리 화면만 이 문서를 칸으로 넣을 수 있습니다.
MAP_FRAME_CONTENT_SECURITY_POLICY = (
    "default-src 'none'; script-src 'self' https://dapi.kakao.com https://t1.kakaocdn.net; "
    "img-src 'self' data: https://t1.kakaocdn.net https://mts.kakaocdn.net; "
    "style-src 'self' 'unsafe-inline'; connect-src 'none'; object-src 'none'; base-uri 'none'; "
    "form-action 'none'; frame-ancestors 'self'; upgrade-insecure-requests"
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
    def __init__(self, app: ASGIApp, *, allow_map_frame: bool = False) -> None:
        self.app = app
        # True(여행 기능 켜짐)일 때만 지도 칸 문서에 카카오 지도용 규칙을 붙입니다.
        self.allow_map_frame = allow_map_frame

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        is_api = scope["path"].startswith("/api/")
        is_map_frame = self.allow_map_frame and scope["path"] == MAP_FRAME_PATH

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                present = {key.lower() for key, _ in headers}

                def add(name: bytes, value: str) -> None:
                    if name not in present:
                        headers.append((name, value.encode("latin-1")))

                add(b"x-content-type-options", "nosniff")
                if is_map_frame:
                    # 카카오는 지도 키를 '등록한 주소에서 온 요청'에만 내줍니다. 그래서 지도 칸에서는
                    # 주소의 앞부분(http://localhost:8000)만 알려 줍니다. 경로나 사용자의 글은 담기지 않습니다.
                    add(b"referrer-policy", "origin")
                    add(b"x-frame-options", "SAMEORIGIN")
                    add(b"content-security-policy", MAP_FRAME_CONTENT_SECURITY_POLICY)
                    message = {**message, "headers": headers}
                    await send(message)
                    return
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
