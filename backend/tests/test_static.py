"""빌드된 화면(frontend/dist)이 있을 때 백엔드가 화면도 함께 내보내는지 확인합니다."""

import pytest


@pytest.fixture
def site(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text(
        "<!doctype html><title>마음톡</title><div id=root></div>", encoding="utf-8"
    )
    (dist / "assets" / "app.js").write_text("console.log('마음톡')", encoding="utf-8")
    return dist


def test_built_frontend_is_served_at_root(make_client, site):
    client = make_client(static_dir=site)
    page = client.get("/")
    assert page.status_code == 200
    assert "<title>마음톡</title>" in page.text
    assert page.headers["content-type"].startswith("text/html")
    assert client.get("/assets/app.js").status_code == 200


def test_page_cannot_send_data_to_other_servers(make_client, site):
    """화면에 붙는 규칙(CSP): 같은 주소로만 요청할 수 있고, 외부 스크립트는 실행되지 않습니다."""
    policy = make_client(static_dir=site).get("/").headers["content-security-policy"]
    assert "default-src 'self'" in policy
    assert "connect-src 'self'" in policy
    assert "frame-ancestors 'none'" in policy
    assert "http:" not in policy and "https:" not in policy and "*" not in policy


def test_api_still_works_next_to_static_files(make_client, site):
    client = make_client(static_dir=site)
    assert client.get("/api/health").json()["status"] == "ready"
    assert client.post("/api/chat", json={"message": "안녕하세요"}).status_code == 200
    assert client.get("/api/unknown").status_code == 404
    assert client.get("/no-such-page").status_code == 404


def test_files_outside_the_site_folder_cannot_be_read(make_client, site, tmp_path):
    (tmp_path / "secret.txt").write_text("비밀", encoding="utf-8")
    client = make_client(static_dir=site)
    for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/assets/../../secret.txt"):
        assert client.get(path).status_code in (400, 404)


def test_without_a_build_the_root_explains_what_to_do(client):
    response = client.get("/")
    body = response.json()
    assert "npm run dev" in body["message"]
    assert body["health"] == "/api/health"
    # 화면을 빌드한 뒤 다시 열었을 때 이 안내가 남아 있지 않도록, 이 응답도 매번 서버에 확인하게 합니다.
    assert response.headers["cache-control"] == "no-cache"


# ── 새 버전으로 바꾼 뒤에 예전 화면이 남지 않게 ───────────────────
#
# 브라우저는 받은 파일을 기억해 두었다가 다시 씁니다. 서버가 아무 말도 하지 않으면 "당분간 안 바뀌겠지" 하고
# 짐작해서, 한동안 서버에 묻지도 않습니다. 그래서 화면을 새로 빌드했는데도 예전 화면이 보이는 일이 있었습니다.
# `Cache-Control: no-cache` 는 "기억해 두어도 되지만, 쓰기 전에 꼭 서버에 확인하라"는 뜻입니다.


@pytest.mark.parametrize("path", ["/", "/index.html", "/assets/app.js"])
def test_browser_must_ask_the_server_before_reusing_a_screen_file(make_client, site, path):
    response = make_client(static_dir=site).get(path)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-cache"
    # 브라우저가 "이 지문 그대로인가요?" 하고 물을 때 쓰는 값들입니다.
    assert response.headers["etag"] and response.headers["last-modified"]


def test_unchanged_screen_file_is_answered_without_sending_it_again(make_client, site):
    """파일이 그대로면 내용 없이 304("그대로예요")로 답합니다. 그래서 매번 물어도 느려지지 않습니다."""
    client = make_client(static_dir=site)
    first = client.get("/")
    again = client.get("/", headers={"If-None-Match": first.headers["etag"]})
    assert again.status_code == 304
    assert again.content == b""
    # 이 답에도 같은 말이 붙어야, 브라우저가 다음에도 서버에 묻습니다.
    assert again.headers["cache-control"] == "no-cache"
    assert again.headers["etag"] == first.headers["etag"]


@pytest.mark.parametrize("name", ["index.html", "assets/app.js"])
def test_changed_screen_file_is_sent_again(make_client, site, name):
    """화면을 새로 빌드해 파일이 바뀌면, 브라우저가 예전 지문을 들고 물었을 때 새 파일을 보냅니다."""
    client = make_client(static_dir=site)
    old = client.get(f"/{name}")
    (site / name).write_text("<!doctype html><title>마음톡 새 버전</title>", encoding="utf-8")

    new = client.get(
        f"/{name}",
        headers={"If-None-Match": old.headers["etag"], "If-Modified-Since": old.headers["last-modified"]},
    )
    assert new.status_code == 200
    assert "마음톡 새 버전" in new.text
    assert new.headers["etag"] != old.headers["etag"]
    assert new.headers["cache-control"] == "no-cache"


def test_conversation_answers_are_still_never_stored(make_client, site):
    """화면 파일과 달리, 대화가 담기는 API 응답은 브라우저가 아예 저장하지 못하게 합니다(no-store)."""
    client = make_client(static_dir=site)
    for response in (
        client.get("/api/health"),
        client.post("/api/chat", json={"message": "안녕하세요"}),
        client.get("/api/unknown"),
    ):
        assert response.headers["cache-control"] == "no-store"
    # 없는 화면 파일을 물었을 때의 답은 화면 쪽 규칙을 따릅니다.
    assert client.get("/no-such-page").headers["cache-control"] == "no-cache"
