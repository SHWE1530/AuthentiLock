from app.models.user import User


def test_health_endpoint(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["status"] == "ok"
    assert data["database"] == "connected"


def test_password_hashing(app):
    u = User(email="hash@test.local", full_name="Hash Test", role="CUSTOMER")
    u.set_password("StrongPass!99")
    assert u.password_hash != "StrongPass!99"
    assert u.check_password("StrongPass!99") is True
    assert u.check_password("WrongPass") is False


def test_valid_and_invalid_login(client, demo_users):
    # Invalid login
    resp = client.post(
        "/auth/login",
        data={"email": "customer1@authentilock.demo", "password": "WrongPassword"},
        follow_redirects=False,
    )
    assert resp.status_code == 401

    # Valid login for all 5 roles
    role_routes = [
        ("admin@authentilock.demo", "/admin/dashboard"),
        ("manufacturer@authentilock.demo", "/manufacturer/dashboard"),
        ("seller@authentilock.demo", "/seller/dashboard"),
        ("customer1@authentilock.demo", "/customer/dashboard"),
        ("investigator@authentilock.demo", "/investigator/dashboard"),
    ]
    for email, expected_path in role_routes:
        resp = client.post(
            "/auth/login",
            data={"email": email, "password": "TestPass@123"},
            follow_redirects=False,
        )
        assert resp.status_code == 302
        assert expected_path in resp.headers["Location"]
        client.post("/auth/logout")


def test_unauthorized_and_role_access_restriction(client, demo_users):
    # Unauthenticated redirect to login
    resp = client.get("/admin/dashboard", follow_redirects=False)
    assert resp.status_code == 302
    assert "/auth/login" in resp.headers["Location"]

    # Customer cannot access admin, manufacturer, seller, or investigator dashboards
    client.post(
        "/auth/login",
        data={"email": "customer1@authentilock.demo", "password": "TestPass@123"},
    )
    for forbidden_path in [
        "/admin/dashboard",
        "/manufacturer/dashboard",
        "/seller/dashboard",
        "/investigator/dashboard",
    ]:
        resp = client.get(forbidden_path)
        assert resp.status_code == 403
