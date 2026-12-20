"""요청이 API에 닿기 전에 거치는 검문소(미들웨어).

상담 내용은 민감하므로 "이 컴퓨터의 이 화면에서 온 요청"만 받도록 좁혀 둡니다.

- LocalOnlyMiddleware       : 다른 웹사이트가 사용자의 브라우저를 이용해 이 서버를 몰래 부르지 못하게 합니다.
- SecurityHeadersMiddleware : 대화가 담긴 API 응답은 브라우저가 디스크에 저장(캐시)하지 않게 하고,
                              화면 파일은 쓸 때마다 서버에 "바뀌었나요?" 하고 묻게 합니다.
                              또 화면이 외부로 자료를 보내지 못하게 하는 머리말(헤더)을 붙입니다.
                              여행 기능이 켜져 있으면 '지도 칸' 문서 하나에만 카카오 지도 서버를 허용합니다.

화면 파일은 브라우저가 기억해 둔 것을 '묻지도 않고' 쓰지 못하게 합니다
    아무 말도 안 붙이면 브라우저는 "오래 안 바뀐 파일이니 당분간도 안 바뀌겠지" 하고 짐작해서, 한동안
    서버에 묻지 않고 기억해 둔 파일을 그대로 씁니다(보통 만든 지 열흘 된 파일이면 하루쯤). 그러면 새 버전으로
    바꾼 뒤에도 예전 화면이 보입니다. 그래서 화면 파일에는 `Cache-Control: no-cache` 를 붙입니다.
    "저장해 두어도 되지만, 쓰기 전에 꼭 서버에 확인하라"는 뜻입니다. 파일이 그대로면 서버는 내용 없이
    304("그대로예요")만 답하므로 느려지지 않습니다.

지도 칸은 상담 화면과 '다른 주소'에서 엽니다
    카카오 지도 스크립트는 다른 회사가 만든 코드입니다. 브라우저는 주소(출처)가 다른 문서끼리는 서로의
    내용을 읽지 못하게 막습니다. 그래서 같은 컴퓨터를 가리키는 두 이름을 나눠 씁니다.
        화면이 http://localhost:8000 이면  → 지도 칸은 http://127.0.0.1:8000/travel-map.html
        화면이 http://127.0.0.1:8000 이면 → 지도 칸은 http://localhost:8000/travel-map.html
    이렇게 하면 지도 칸 안의 스크립트는 상담 대화가 있는 화면을 들여다볼 수 없습니다.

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
# form-action 'none'  : 양식을 제출하는 방법으로도 보낼 수 없습니다.
# upgrade-insecure-requests : 지도 스크립트가 http 로 부르는 그림도 https 로 바꿔서 받습니다.
# frame-ancestors     : 이 문서를 칸으로 넣을 수 있는 화면. 아래 map_frame_policy() 가 채웁니다.
_MAP_FRAME_RULES = (
    "default-src 'none'; script-src 'self' https://dapi.kakao.com https://t1.kakaocdn.net; "
    "img-src 'self' data: https://t1.kakaocdn.net https://mts.kakaocdn.net; "
    "style-src 'self' 'unsafe-inline'; connect-src 'none'; object-src 'none'; base-uri 'none'; "
    "form-action 'none'; frame-ancestors {parent}; upgrade-insecure-requests"
)

# 브라우저가 응답을 기억해 두는 방법(Cache-Control).
# - API 응답   : 대화가 담기므로 아예 저장하지 않습니다.
# - 그 밖(화면) : 저장은 하되, 쓸 때마다 서버에 바뀌었는지 묻습니다. 이름에 지문이 든 파일(assets/…)도
#                 같은 규칙입니다. 같은 컴퓨터 안의 서버라 묻는 데 드는 시간은 거의 없습니다.
_API_CACHE = "no-store"
_PAGE_CACHE = "no-cache"

# 같은 컴퓨터를 가리키는 두 이름. 화면과 지도 칸이 서로 다른 이름을 씁니다.
_TWIN_HOSTS = {"localhost": "127.0.0.1", "127.0.0.1": "localhost"}


def twin_origin(scheme: str, host: str | None) -> str | None:
    """같은 컴퓨터를 가리키는 '다른 이름'의 주소를 돌려줍니다. 없으면 None.

    예: ("http", "localhost:8000") → "http://127.0.0.1:8000"
        ("http", "127.0.0.1:8000") → "http://localhost:8000"
    """
    name, _, port = (host or "").strip().lower().partition(":")
    twin = _TWIN_HOSTS.get(name)
    if twin is None or scheme not in ("http", "https") or (port and not port.isdigit()):
        return None
    return f"{scheme}://{twin}:{port}" if port else f"{scheme}://{twin}"


def map_frame_policy(parent: str | None) -> str:
    """지도 칸 문서에 붙이는 규칙. parent: 이 문서를 칸으로 넣을 수 있는 화면의 주소(없으면 아무도 못 넣음)"""
    return _MAP_FRAME_RULES.format(parent=parent or "'none'")


def page_policy(map_frame: str | None = None) -> str:
    """화면(HTML)에 붙이는 규칙. map_frame: 지도 칸을 열 수 있는 주소(여행 기능이 켜져 있을 때만 줍니다)"""
    if map_frame is None:
        return _CONTENT_SECURITY_POLICY
    # 칸(iframe)으로 넣을 수 있는 것은 '다른 이름의 우리 서버' 하나뿐입니다. 나머지 규칙은 그대로입니다.
    return f"{_CONTENT_SECURITY_POLICY}; frame-src {map_frame}"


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
        # 이 요청이 온 주소의 '다른 이름'. 화면에는 "지도 칸을 여기서 열어도 된다"로,
        # 지도 칸에는 "이 화면만 나를 넣을 수 있다"로 씁니다. 같은 주소끼리는 서로 넣을 수 없습니다.
        twin = (
            twin_origin(scope.get("scheme", "http"), _header(scope, b"host"))
            if self.allow_map_frame
            else None
        )

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                present = {key.lower() for key, _ in headers}

                def add(name: bytes, value: str) -> None:
                    if name not in present:
                        headers.append((name, value.encode("latin-1")))

                add(b"x-content-type-options", "nosniff")
                # 대화가 담긴 응답은 브라우저가 저장하지 않게, 화면 파일은 쓸 때마다 서버에 확인하게 합니다.
                # (지도 칸 문서와 "그대로예요"(304) 응답에도 붙습니다.)
                add(b"cache-control", _API_CACHE if is_api else _PAGE_CACHE)
                if is_map_frame:
                    # 카카오는 지도 키를 '등록한 주소에서 온 요청'에만 내줍니다. 그래서 지도 칸에서는
                    # 주소의 앞부분(http://127.0.0.1:8000)만 알려 줍니다. 경로나 사용자의 글은 담기지 않습니다.
                    add(b"referrer-policy", "origin")
                    # X-Frame-Options 로는 "다른 이름의 우리 화면 하나만 허용"을 적을 수 없어서 붙이지 않습니다.
                    # 같은 일을 아래 규칙의 frame-ancestors 가 합니다.
                    add(b"content-security-policy", map_frame_policy(twin))
                    message = {**message, "headers": headers}
                    await send(message)
                    return
                add(b"referrer-policy", "no-referrer")
                add(b"x-frame-options", "DENY")
                if not is_api:
                    add(b"content-security-policy", page_policy(twin))
                    # 이 화면이 연 창, 이 화면을 연 창과 서로의 내용을 건드릴 수 없게 떼어 놓습니다.
                    # (지도 칸이 새 창을 열어도 그 창을 조종할 수 없습니다.)
                    add(b"cross-origin-opener-policy", "same-origin")
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_headers)
