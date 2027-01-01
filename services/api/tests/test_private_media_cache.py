from test_health import register_and_login


def test_private_media_api_responses_are_never_cached(client):
    token = register_and_login(client, "private-cache@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    responses = [
        client.get("/api/v1/media", headers=headers),
        client.get("/api/v1/media/storage", headers=headers),
        client.get("/api/v1/media/" + "a" * 32 + "/download", headers=headers),
        client.get("/api/v1/media/" + "a" * 32 + "/preview", headers=headers),
        client.get("/api/v1/media"),
    ]

    for response in responses:
        assert response.headers["cache-control"] == "private, no-store"
        assert response.headers["pragma"] == "no-cache"


def test_private_auth_api_responses_are_never_cached(client):
    token = register_and_login(client, "private-auth-cache@example.com")
    responses = [
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}),
        client.get("/api/v1/auth/me"),
    ]

    for response in responses:
        assert response.headers["cache-control"] == "private, no-store"
        assert response.headers["pragma"] == "no-cache"
