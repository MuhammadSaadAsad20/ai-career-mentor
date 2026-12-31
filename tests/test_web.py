"""Serving the built web app next to the API."""

import json

import pytest

from app import web
from app.services.scoring import RUBRICS
from tests.conftest import code_in
from tests.databases import ROOT
from tests.test_accounts import SAM, assert_error
from tests.test_accounts import URL as AUTH


@pytest.fixture
def dist(tmp_path, monkeypatch):
    folder = tmp_path / "dist"
    (folder / "assets").mkdir(parents=True)
    (folder / "index.html").write_text("<title>The page</title>")
    (folder / "favicon.svg").write_text("<svg/>")
    (folder / "assets" / "index-abc.js").write_text("run()")
    (tmp_path / "secret.txt").write_text("secret")
    monkeypatch.setattr(web, "DIST", folder)
    return folder


@pytest.mark.parametrize("path", ["/", "/interviews/7", "/confirm", "/not/a/page"])
def test_every_address_opens_the_page(client, dist, path):
    response = client.get(path)
    assert (response.status_code, response.text) == (200, "<title>The page</title>")
    assert "script-src 'self'" in response.headers["content-security-policy"]
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert response.headers["cache-control"] == "no-cache"


def test_built_files_are_served(client, dist):
    script = client.get("/assets/index-abc.js")
    assert script.text == "run()"
    assert script.headers["content-type"].startswith("text/javascript")
    assert "immutable" in script.headers["cache-control"]
    assert client.get("/favicon.svg").text == "<svg/>"


def test_a_missing_file_or_endpoint_is_not_the_page(client, dist):
    assert_error(client.get("/assets/old.js"), 404, "http_error")
    assert_error(client.get("/api/v1/nothing"), 404, "http_error")
    assert_error(client.get("/api"), 404, "http_error")


@pytest.mark.parametrize("path", ["/%2e%2e/secret.txt", "/..%2fsecret.txt", "/..%5csecret.txt"])
def test_files_outside_the_folder_are_never_served(client, dist, path):
    assert "secret" not in client.get(path).text


def test_without_a_build_it_explains_what_to_do(client, tmp_path, monkeypatch):
    monkeypatch.setattr(web, "DIST", tmp_path / "missing")
    response = client.get("/")
    assert response.status_code == 503
    assert "npm run build" in response.text
    assert client.get("/health").status_code == 200


def test_emailed_links_carry_the_code_where_servers_cannot_see_it(client, mailbox, candidate):
    client.post(f"{AUTH}/signup", json=SAM)
    confirmation = mailbox.emails[-1]
    assert f"http://localhost:8000/confirm#code={code_in(confirmation)}" in confirmation.body
    candidate("Eve")
    client.post(f"{AUTH}/forgot-password", json={"email": "eve@example.com"})
    reset = mailbox.emails[-1]
    assert f"http://localhost:8000/reset-password#code={code_in(reset)}" in reset.body


def test_the_web_app_explains_scores_with_the_real_weights():
    shown = json.loads((ROOT / "web" / "src" / "rubric.json").read_text())
    assert {int(version): weights for version, weights in shown.items()} == RUBRICS
