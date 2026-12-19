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
    body = client.get("/").json()
    assert "npm run dev" in body["message"]
    assert body["health"] == "/api/health"
