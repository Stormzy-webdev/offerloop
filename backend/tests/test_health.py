def test_health_identifies_offerloop(client):
    body = client.get("/api/health").json()
    assert body["app"] == "offerloop"
    assert isinstance(body["pid"], int)
    assert len(body["token"]) == 32


def test_unknown_api_path_is_json_404(client):
    response = client.get("/api/does-not-exist")
    assert response.status_code == 404
    assert response.json()["detail"] == "Not found"
