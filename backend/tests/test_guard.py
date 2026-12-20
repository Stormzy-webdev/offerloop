"""The local-only guard: other websites can't talk to the server."""


def test_requests_addressed_to_localhost_work(client):
    assert client.get("/api/health", headers={"host": "127.0.0.1:8770"}).status_code == 200
    assert client.get("/api/health", headers={"host": "localhost:5173"}).status_code == 200


def test_another_host_name_is_refused(client):
    """DNS rebinding: a page's own name resolves to 127.0.0.1 but still arrives as its own Host."""
    refused = client.get("/api/health", headers={"host": "evil.example:8770"})
    assert refused.status_code == 403 and "localhost" in refused.json()["detail"]


def test_changes_from_another_site_are_refused(client):
    for origin in ("https://evil.example", "http://evil.example:8770", "null"):
        response = client.post("/api/system/quit", headers={"origin": origin})
        assert response.status_code == 403, origin


def test_changes_from_the_app_itself_and_from_tools_work(client):
    body = {"raw_text": "Junior Developer at Fictional Co. Plenty of detail here to be saved."}
    for headers in ({"origin": "http://127.0.0.1:8770"}, {"origin": "http://localhost:5173"}, {}):
        assert client.post("/api/jobs", json=body, headers=headers).status_code == 201, headers


def test_reading_from_another_site_is_still_refused_by_host(client):
    # A GET carries no Origin check, but a rebinding page still sends its own Host header.
    assert client.get("/api/jobs", headers={"host": "evil.example", "origin": "https://evil.example"}).status_code == 403
