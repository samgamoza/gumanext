"""The ComfyUI image backend against a simulated server: submit, wait, fetch, and every way it can go wrong."""

from __future__ import annotations

import json
import re

import httpx
import pytest

from app.agents.comfyui import DEFAULT_WORKFLOW, ComfyUIError, ComfyUIImageGenerator, fill_workflow
from app.agents.image_client import build_image_generator
from app.domains.website_factory.images import _SCENES, ImageRequest, image_prompt
from app.services import asset_service
from app.services.asset_service import AssetService

JPEG = b"\xff\xd8\xff\xc0\x00\x11\x08" + (896).to_bytes(2, "big") + (1600).to_bytes(2, "big") + b"\x03" + b"\x00" * 12
REQUEST = ImageRequest("plumbing", "hero", {}, seed=42)


class FakeComfyUI:
    """Finishes a job on the second poll."""

    def __init__(self, *, job: dict | None = None, reject: str | None = None, image: bytes = JPEG) -> None:
        self.job = job or {"outputs": {"image": {"images": [
            {"filename": "a.png", "subfolder": "", "type": "temp"}]}}, "status": {"messages": []}}
        self.reject, self.image = reject, image
        self.graph: dict = {}
        self.polls = 0
        self.calls: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.calls.append(path)
        if path == "/prompt":
            body = json.loads(request.content)
            self.graph, self.job_id = body["prompt"], body["prompt_id"]
            return httpx.Response(400, text=self.reject) if self.reject else httpx.Response(
                200, json={"prompt_id": self.job_id})
        if path.startswith("/history/"):
            self.polls += 1
            return httpx.Response(200, json={self.job_id: self.job} if self.polls > 1 else {})
        if path == "/view":
            assert request.url.params["type"] == "temp" and request.url.params["preview"].startswith("jpeg")
            return httpx.Response(200, content=self.image)
        return httpx.Response(200, json={})

    def generator(self, **kwargs) -> ComfyUIImageGenerator:
        return ComfyUIImageGenerator("http://comfy.test", poll_seconds=0, transport=httpx.MockTransport(self), **kwargs)


def test_generates_a_jpeg_from_the_default_workflow():
    server = FakeComfyUI()
    image = server.generator().generate(REQUEST)
    assert (image.data, image.mime_type, image.model) == (JPEG, "image/jpeg", "z-image-turbo")
    assert (image.width, image.height) == (1600, 896)
    assert server.graph["sampler"]["inputs"]["seed"] == 42  # numbers stay numbers
    assert server.graph["latent"]["inputs"] == {"width": 1600, "height": 896, "batch_size": 1}  # multiples of 16
    assert "bathroom" in server.graph["positive"]["inputs"]["text"]
    assert "{{" not in json.dumps(server.graph)


def test_placeholders_also_fill_inside_longer_text():
    assert fill_workflow({"t": ["photo: {{prompt}}", "{{seed}}"]}, {"prompt": "x", "seed": 1}) == {"t": ["photo: x", 1]}


@pytest.mark.parametrize(("server", "message"), [
    (FakeComfyUI(reject="unet_name not in list"), "unet_name not in list"),
    (FakeComfyUI(job={"outputs": {}, "status": {"messages": [
        ["execution_error", {"exception_message": "out of memory"}]]}}), "out of memory"),
    (FakeComfyUI(job={"outputs": {}, "status": None}), "saves none"),
    (FakeComfyUI(image=b"<html>"), "unsupported image format"),
])
def test_failures_say_what_went_wrong(server, message):
    with pytest.raises(ComfyUIError, match=message):
        server.generator().generate(REQUEST)


def test_a_job_that_never_finishes_is_cancelled():
    server = FakeComfyUI()
    with pytest.raises(ComfyUIError, match="did not finish"):
        server.generator(timeout=0).generate(REQUEST)
    assert server.calls[-1] == f"/api/jobs/{server.job_id}/cancel"


def test_library_files_photographs_by_model_and_survives_an_outage(seeded, settings, monkeypatch):
    monkeypatch.setattr(settings, "image_backend", "comfyui")
    assert build_image_generator(settings).workflow == DEFAULT_WORKFLOW
    server = FakeComfyUI()
    monkeypatch.setattr(asset_service, "build_image_generator", lambda s: server.generator())

    def ask(template: str):
        return AssetService(seeded, settings).library_image(industry="plumbing", category="hero", palette={},
                                                            style=template, variety_seed="same")

    first = ask("template-a")
    assert first.mime_type == "image/jpeg" and "/z-image-turbo-" in first.storage_key
    assert ask("template-b").id == first.id and server.calls.count("/prompt") == 1  # reused, not generated again

    down = FakeComfyUI(reject="down")
    monkeypatch.setattr(asset_service, "build_image_generator", lambda s: down.generator())
    fallback = AssetService(seeded, settings).library_image(industry="dental", category="hero", palette={},
                                                            style="template-a", variety_seed="same")
    assert fallback.mime_type == "image/svg+xml"  # the site is still built


def test_prompts_never_mention_what_the_picture_is_for():
    """With "website hero photograph for a business", Z-Image painted menus and monitors into 8 of 9 pictures."""
    banned = {"website", "hero", "banner", "business", "logo", "text", "sign", "signage", "storefront"}
    for industry in _SCENES:
        prompt = image_prompt(industry, "hero").lower()
        assert not banned & set(re.findall(r"[a-z]+", prompt)), prompt
