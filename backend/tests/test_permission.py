import os

for k, v in dict(MONGO_URL="mongomock://local", DB_NAME="engihub_test", ADMIN_PASSWORD="pw",
                 ADMIN_TOKEN_SECRET="x" * 32, CORS_ORIGINS="http://test").items():
    os.environ.setdefault(k, v)

import httpx  # noqa: E402
import pytest_asyncio  # noqa: E402

from lib import cache, security  # noqa: E402
from lib.db import db  # noqa: E402
from server import app  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
PDF = b"%PDF-1.4\n" + b"0" * 64


@pytest_asyncio.fixture
async def api(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    security._buckets.clear()
    cache.clear()
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://test/api") as c:
            await db.resources.delete_many({})
            yield c


async def post(api, files=None, **fields):
    course = (await api.get("/catalog")).json()["courses"][0]
    data = {"course_id": course["id"], "title": "Slides", "type": "slides", "kind": "link",
            "url": "https://example.com/s", **fields}
    return await api.post("/resources", data=data, files=files)


async def test_permission_answer_is_required(api):
    assert (await post(api)).status_code == 422


async def test_no_needs_a_valid_creator_email(api):
    assert (await post(api, permission="no")).json()["detail"] == "creator_email_required"
    assert (await post(api, permission="no", creator_email="not-an-email")).json()["detail"] == "invalid_email"
    r = await post(api, permission="no", creator_email="dr.x@ksu.edu.sa")
    assert r.status_code == 200, r.text
    assert "creator_email" not in r.json() and "permission" not in r.json()
    doc = await db.resources.find_one({"id": r.json()["id"]})
    assert doc["permission"] == "no" and doc["creator_email"] == "dr.x@ksu.edu.sa" and doc["permission_image"] is None


async def test_yes_needs_an_image(api):
    assert (await post(api, permission="yes")).json()["detail"] == "permission_image_required"
    bad = await post(api, permission="yes", files={"permission_image": ("p.png", b"hello", "image/png")})
    assert bad.status_code == 415 and bad.json()["detail"] == "not_image"
    big = await post(api, permission="yes", files={"permission_image": ("p.png", PNG + b"0" * (5 * 1024 * 1024), "image/png")})
    assert big.status_code == 413 and big.json()["detail"] == "image_too_large"
    assert await db.resources.count_documents({}) == 0


async def test_yes_with_pdf_stores_image_and_admin_can_view_then_delete(api):
    files = {"permission_image": ("p.png", PNG, "image/png"), "file": ("s.pdf", PDF, "application/pdf")}
    r = await post(api, permission="yes", kind="pdf", files=files)
    assert r.status_code == 200, r.text
    rid = r.json()["id"]
    name = (await db.resources.find_one({"id": rid}))["permission_image"]
    assert name.endswith(".png")

    assert (await api.get(f"/admin/resources/{rid}/permission-image")).status_code == 401
    course = (await api.get(f"/courses/{r.json()['course_id']}")).json()
    assert "permission_image" not in str(course) and "creator_email" not in str(course)

    assert (await api.post("/admin/login", json={"password": "pw"})).status_code == 200
    img = await api.get(f"/admin/resources/{rid}/permission-image")
    assert img.status_code == 200 and img.headers["content-type"] == "image/png" and img.content == PNG
    items = (await api.get("/admin/overview")).json()["permissions"]
    assert [(i["resource"]["id"], i["permission"], i["has_image"]) for i in items] == [(rid, "yes", True)]

    assert (await api.delete(f"/admin/resources/{rid}")).status_code == 200
    assert await db.pdf_files.count_documents({"name": name}) == 0
