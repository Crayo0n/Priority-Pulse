import os
from urllib.parse import urlparse

from app.core.limiter import limiter

MINIMAL_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00"
    b"\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
)


def test_health_and_root(client):
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    root = client.get("/")
    assert root.status_code == 200
    assert "Priority Pulse" in root.json()["message"]

    status_res = client.get("/api/v1/status/")
    assert status_res.status_code == 200
    assert status_res.json()["status"] == "ok"


def test_missing_or_invalid_api_key_rejected(client):
    res_missing = client.get("/api/v1/usuarios/leaderboard")
    assert res_missing.status_code == 401

    res_wrong = client.get("/api/v1/usuarios/leaderboard", headers={"x-api-key": "wrong-key"})
    assert res_wrong.status_code == 401


def test_registration_prevents_role_escalation_and_duplicates(client, api_headers):
    payload = {
        "nombre": "Alice Dev",
        "nombre_usuario": "alicedev",
        "correo": "alice@example.com",
        "password": "StrongPassword123!",
        "rol": "admin",
    }
    res = client.post("/api/v1/usuarios/", json=payload, headers=api_headers)
    assert res.status_code == 201
    data = res.json()
    assert data["rol"] == "user"
    assert data["correo"] == "alice@example.com"

    dup_email = client.post("/api/v1/usuarios/", json=payload, headers=api_headers)
    assert dup_email.status_code == 400

    dup_user = client.post(
        "/api/v1/usuarios/",
        json={**payload, "correo": "alice2@example.com"},
        headers=api_headers,
    )
    assert dup_user.status_code == 400


def test_login_and_admin_rbac(client, api_headers, create_user_and_token):
    _, _, user_headers = create_user_and_token("user@example.com", "regularuser", "Secret123!", rol="user")
    _, _, admin_headers = create_user_and_token("admin@example.com", "adminuser", "Admin123!", rol="admin")

    user_login = client.post(
        "/api/v1/usuarios/login",
        json={"correo": "user@example.com", "password": "Secret123!"},
        headers=api_headers,
    )
    assert user_login.status_code == 200
    assert "access_token" in user_login.json()

    user_admin_login = client.post(
        "/api/v1/usuarios/login/admin",
        json={"correo": "user@example.com", "password": "Secret123!"},
        headers=api_headers,
    )
    assert user_admin_login.status_code == 403

    admin_analytics_denied = client.get("/api/v1/analitica/dashboard", headers=user_headers)
    assert admin_analytics_denied.status_code == 403

    admin_analytics_ok = client.get("/api/v1/analitica/dashboard", headers=admin_headers)
    assert admin_analytics_ok.status_code == 200


def test_password_change_auth_idor_and_success(client, api_headers, create_user_and_token):
    user_a_id, _, headers_a = create_user_and_token("a@example.com", "usera", "OldPass123!")
    _, _, headers_b = create_user_and_token("b@example.com", "userb", "OtherPass123!")

    unauth = client.put(
        f"/api/v1/usuarios/{user_a_id}/password",
        json={"password_actual": "OldPass123!", "nueva_password": "NewPassword456!"},
    )
    assert unauth.status_code == 401

    idor = client.put(
        f"/api/v1/usuarios/{user_a_id}/password",
        json={"password_actual": "OldPass123!", "nueva_password": "NewPassword456!"},
        headers=headers_b,
    )
    assert idor.status_code == 403

    too_short = client.put(
        f"/api/v1/usuarios/{user_a_id}/password",
        json={"password_actual": "OldPass123!", "nueva_password": "short"},
        headers=headers_a,
    )
    assert too_short.status_code == 400

    wrong_current = client.put(
        f"/api/v1/usuarios/{user_a_id}/password",
        json={"password_actual": "WrongPass!", "nueva_password": "NewPassword456!"},
        headers=headers_a,
    )
    assert wrong_current.status_code == 400

    ok = client.put(
        f"/api/v1/usuarios/{user_a_id}/password",
        json={"password_actual": "OldPass123!", "nueva_password": "NewPassword456!"},
        headers=headers_a,
    )
    assert ok.status_code == 200

    relogin = client.post(
        "/api/v1/usuarios/login",
        json={"correo": "a@example.com", "password": "NewPassword456!"},
        headers=api_headers,
    )
    assert relogin.status_code == 200


def test_is_oauth_requires_auth_and_owner(client, create_user_and_token):
    user_a_id, _, headers_a = create_user_and_token("oa@example.com", "oauth_a")
    _, _, headers_b = create_user_and_token("ob@example.com", "oauth_b")

    assert client.get(f"/api/v1/usuarios/{user_a_id}/is-oauth").status_code == 401
    assert client.get(f"/api/v1/usuarios/{user_a_id}/is-oauth", headers=headers_b).status_code == 403

    ok = client.get(f"/api/v1/usuarios/{user_a_id}/is-oauth", headers=headers_a)
    assert ok.status_code == 200
    assert ok.json() == {"is_oauth": False}


def test_avatar_upload_validation_and_cleanup(client, create_user_and_token):
    user_id, _, headers = create_user_and_token("avatar@example.com", "avataruser")

    bad_file = client.post(
        f"/api/v1/usuarios/{user_id}/avatar",
        files={"file": ("evil.html", b"<script>alert(1)</script>", "text/html")},
        headers=headers,
    )
    assert bad_file.status_code == 400

    good_file = client.post(
        f"/api/v1/usuarios/{user_id}/avatar",
        files={"file": ("avatar.png", MINIMAL_PNG, "image/png")},
        headers=headers,
    )
    assert good_file.status_code == 200
    foto_url = good_file.json()["foto_perfil"]
    assert foto_url.startswith("/static/uploads/")

    uploaded_name = os.path.basename(urlparse(foto_url).path)
    candidate_paths = [
        os.path.join("static", "uploads", uploaded_name),
        os.path.join("..", "Flask", "static", "uploads", uploaded_name),
    ]
    for path in candidate_paths:
        if os.path.exists(path):
            os.remove(path)


def test_rate_limiter_returns_429(client):
    limiter.enabled = True
    limiter._storage.reset()
    try:
        statuses = [client.get("/api/v1/status/").status_code for _ in range(6)]
        assert statuses[:5] == [200] * 5
        assert statuses[5] == 429
    finally:
        limiter.enabled = False
        limiter._storage.reset()
