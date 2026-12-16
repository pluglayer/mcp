import asyncio

from httpx import ASGITransport, AsyncClient
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

from pluglayer_mcp import remote


def _app(seen=None):
    async def endpoint(_request):
        if seen is not None:
            from pluglayer_mcp.credentials import resolve_api_key

            seen.append(resolve_api_key())
        return JSONResponse({"ok": True})

    return remote.BearerMiddleware(Starlette(routes=[Route("/mcp", endpoint, methods=["GET"])]))


def test_remote_api_key_is_request_scoped(monkeypatch):
    from unittest.mock import AsyncMock
    monkeypatch.setattr(remote.BearerValidator, "validate", AsyncMock(return_value=200))
    seen = []

    async def run():
        async with AsyncClient(transport=ASGITransport(app=_app(seen)), base_url="http://test") as client:
            response = await client.get("/mcp", headers={"Authorization": "Bearer ploa_remote_test"})
            assert response.status_code == 200

    asyncio.run(run())
    assert seen == ["ploa_remote_test"]


def test_remote_requires_bearer():
    async def run():
        async with AsyncClient(transport=ASGITransport(app=_app()), base_url="http://test") as client:
            response = await client.get("/mcp")
            assert response.status_code == 401
            assert response.json()["error"] == "authorization_required"
            assert response.headers["WWW-Authenticate"] == (
                'Bearer resource_metadata="http://test/.well-known/oauth-protected-resource"'
            )

    asyncio.run(run())


def test_remote_health_is_public_for_readiness_checks():
    from pluglayer_mcp import remote

    app = remote.mcp.streamable_http_app()

    async def health(_request):
        return remote.JSONResponse({"status": "ok"})

    app.add_route("/healthz", health, methods=["GET"])
    app.add_middleware(remote.BearerMiddleware)

    async def run():
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/healthz")
            assert response.status_code == 200

    asyncio.run(run())


def test_remote_authorization_server_metadata_uses_configured_api_issuer(monkeypatch):
    monkeypatch.setattr(remote.settings, "MCP_OAUTH_ISSUER", "https://api.example.test/v1/mcp/oauth")
    payload = remote.oauth_authorization_server_metadata()
    assert payload["issuer"] == "https://api.example.test/v1/mcp/oauth"
    assert payload["authorization_endpoint"] == "https://api.example.test/v1/mcp/oauth/authorize"


def test_openai_apps_challenge_serves_only_the_configured_token(monkeypatch):
    app = Starlette(routes=[Route("/.well-known/openai-apps-challenge", remote.openai_apps_challenge)])
    app.add_middleware(remote.BearerMiddleware)

    async def run():
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            monkeypatch.setattr(remote.settings, "OPENAI_APPS_CHALLENGE_TOKEN", "")
            assert (await client.get("/.well-known/openai-apps-challenge")).status_code == 404
            monkeypatch.setattr(remote.settings, "OPENAI_APPS_CHALLENGE_TOKEN", " challenge-token \n")
            response = await client.get("/.well-known/openai-apps-challenge")
            assert response.status_code == 200
            assert response.text == "challenge-token"
            assert response.headers["content-type"].startswith("text/plain")

    asyncio.run(run())
