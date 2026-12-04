from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_website_home():
    response = client.get("/website/")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "Spaces for life." in response.text
    assert "Hollovest Assistant" in response.text


def test_website_login():
    response = client.get("/website/login")

    assert response.status_code == 200
    assert 'id="loginForm"' in response.text
    assert 'type="password"' in response.text


def test_website_register():
    response = client.get("/website/register")

    assert response.status_code == 200
    assert 'id="registerForm"' in response.text
    assert 'id="confirmPassword"' in response.text


def test_website_dashboard():
    response = client.get("/website/dashboard")

    assert response.status_code == 200
    assert 'id="dashboardContent" hidden' in response.text
    assert 'id="profileEmail"' in response.text
    assert response.headers["cache-control"] == "no-store"


def test_website_css():
    response = client.get(
        "/customer-static/css/style.css"
    )

    assert response.status_code == 200
    assert "text/css" in response.headers["content-type"]
    assert "--ivory" in response.text
    assert "@media" in response.text


def test_website_javascript():
    response = client.get(
        "/customer-static/js/main.js"
    )

    assert response.status_code == 200
    assert "apiRequest" in response.text
    assert "initializeLogin" in response.text
    assert "initializeRegistration" in response.text


def test_website_does_not_expose_customer_data():
    response = client.get("/website/dashboard")

    assert response.status_code == 200
    assert "password_hash" not in response.text
    assert "token_hash" not in response.text
    assert 'id="profileEmail"></strong>' in response.text


def test_website_profile_requires_authentication():
    response = client.get(
        "/api/v1/auth/customer-profile"
    )

    assert response.status_code == 401