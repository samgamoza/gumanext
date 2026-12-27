"""The ComfyUI image backend against a simulated server: submit, wait, fetch, and every way it can go wrong."""

from __future__ import annotations

import json
import re

import httpx
import pytest

from app.agents.comfyui import DEFAULT_WORKFLOW, ComfyUIError, ComfyUIImageGenerator, fill_workflow
from app.agents.image_client import build_image_generator
from app.core.exceptions import ValidationFailedError
from app.domains.website_factory.images import PHOTO_SCENES, ImageRequest, image_prompt, photo_scenes, scene_suits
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


def photo_settings(settings, monkeypatch, server, size=3):
    monkeypatch.setattr(settings, "image_backend", "comfyui")
    monkeypatch.setattr(settings, "photo_library_size", size)
    monkeypatch.setattr(asset_service, "build_image_generator", lambda s: server.generator())
    return settings


def site_image(db, settings, industry="plumbing", business="shop-1", country=None):
    return AssetService(db, settings).library_image(industry=industry, category="hero", palette={},
                                                    style="template-a", variety_seed=business, country=country)


def test_the_default_backend_is_the_built_in_workflow(settings, monkeypatch):
    monkeypatch.setattr(settings, "image_backend", "comfyui")
    assert build_image_generator(settings).workflow == DEFAULT_WORKFLOW


def test_the_library_makes_one_photograph_per_scene_and_they_wait_for_review(seeded, settings, monkeypatch):
    server = FakeComfyUI()
    service = AssetService(seeded, photo_settings(settings, monkeypatch, server))
    assert service.build_photo_library(["plumbing"]) == {"made": 3, "kept": 0, "rejected_left": 0}
    photos = service.photos(industry="plumbing")
    assert [p.variant for p in photos] == [0, 1, 2] and {p.review_status for p in photos} == {"pending"}
    assert [p.scene for p in photos] == list(photo_scenes("plumbing")[:3])  # three different pictures
    assert len({p.scene for p in photos}) == 3 and all("/z-image-turbo-" in p.storage_key for p in photos)
    assert server.calls.count("/prompt") == 3
    # Running it again makes nothing new.
    assert service.build_photo_library(["plumbing"]) == {"made": 0, "kept": 3, "rejected_left": 0}
    assert server.calls.count("/prompt") == 3


def test_a_site_only_ever_gets_an_approved_photograph_of_its_own_industry(seeded, settings, monkeypatch):
    server = FakeComfyUI()
    service = AssetService(seeded, photo_settings(settings, monkeypatch, server))
    service.build_photo_library(["plumbing"])
    waiting = service.photos(industry="plumbing")

    # Nothing approved yet: artwork, not a photograph nobody has looked at.
    assert site_image(seeded, settings).mime_type == "image/svg+xml"

    approved = service.review_photo(waiting[1].id, approve=True)
    service.review_photo(waiting[0].id, approve=False)
    seeded.commit()
    for business in ("shop-1", "shop-2", "shop-3", "shop-4"):
        assert site_image(seeded, settings, business=business).id == approved.id  # never the rejected or waiting ones
    assert approved.usage_count == 4 and approved.reviewed_at is not None

    # Another industry has no approved photograph: it gets artwork, never plumbing's.
    other = site_image(seeded, settings, industry="dental")
    assert other.mime_type == "image/svg+xml" and other.industry == "dental"
    # Building a site never calls the image server.
    assert server.calls.count("/prompt") == 3


def test_a_business_whose_industry_is_a_guess_gets_artwork_not_a_photograph(seeded, settings, monkeypatch):
    service = AssetService(seeded, photo_settings(settings, monkeypatch, FakeComfyUI()))
    service.build_photo_library(["dental"])
    for photo in service.photos(industry="dental"):
        service.review_photo(photo.id, approve=True)
    seeded.commit()

    def image(confidence: float):
        return service.library_image(industry="dental", category="hero", palette={}, style="template-a",
                                     variety_seed="shop", industry_confidence=confidence)

    assert image(0.95).mime_type == "image/jpeg"  # the listing said "dental"
    assert image(0.7).mime_type == "image/jpeg"  # one clear word in the name
    assert image(0.65).mime_type == "image/svg+xml"  # only a vague word such as "clinic"
    assert image(0.3).mime_type == "image/svg+xml"  # nothing matched
    monkeypatch.setattr(settings, "photo_min_industry_confidence", 0.9)
    assert image(0.7).mime_type == "image/svg+xml"  # the bar can be raised


def test_the_confidence_bar_matches_how_industries_are_guessed():
    from app.core.config import Settings
    from app.domains.business_profile.industry_catalog import classify

    bar = Settings.model_fields["photo_min_industry_confidence"].default
    assert classify("Smile Center", hint="dental")[1] >= bar  # named by the listing
    assert classify("ABC Construction")[1] >= bar  # one clear word
    assert classify("Sunrise Clinic")[1] < bar  # "clinic" could be medical, dental, veterinary...
    assert classify("Golden Star Enterprises")[1] < bar  # no idea


def test_a_rejected_photograph_is_made_again_only_when_asked(seeded, settings, monkeypatch):
    server = FakeComfyUI()
    service = AssetService(seeded, photo_settings(settings, monkeypatch, server))
    service.build_photo_library(["dental"])
    first = service.photos(industry="dental")[0]
    service.review_photo(first.id, approve=False)
    seeded.commit()
    assert service.build_photo_library(["dental"]) == {"made": 0, "kept": 2, "rejected_left": 1}
    assert service.build_photo_library(["dental"], redo_rejected=True) == {"made": 1, "kept": 2, "rejected_left": 0}
    again = [p for p in service.photos(industry="dental") if p.variant == 0 and p.review_status == "pending"]
    assert len(again) == 1 and again[0].storage_key.endswith("-0-r1.jpg") and again[0].scene == first.scene


def test_an_industry_with_no_scenes_has_no_photographs(seeded, settings, monkeypatch):
    service = AssetService(seeded, photo_settings(settings, monkeypatch, FakeComfyUI()))
    assert photo_scenes("general") == ()
    with pytest.raises(ValidationFailedError, match="No scenes"):
        service.build_photo_library(["general"])
    assert site_image(seeded, settings, industry="general").mime_type == "image/svg+xml"


def test_the_library_needs_a_photo_backend(seeded, settings):
    with pytest.raises(ValidationFailedError, match="IMAGE_BACKEND"):
        AssetService(seeded, settings).build_photo_library()


def test_an_outage_stops_the_run_and_keeps_what_was_made(seeded, settings, monkeypatch):
    service = AssetService(seeded, photo_settings(settings, monkeypatch, FakeComfyUI(reject="down")))
    with pytest.raises(ComfyUIError):
        service.build_photo_library(["resort"])
    assert service.photos(industry="resort") == []
    assert site_image(seeded, settings, industry="resort").mime_type == "image/svg+xml"  # sites are still built


def test_every_industry_has_enough_different_scenes_that_describe_only_what_a_camera_sees():
    banned = ("website", "hero", "banner", "logo", "sign", "menu board", "people", "person", "customer", "staff")
    for industry, scenes in PHOTO_SCENES.items():
        for country in ("PH", "US", "GB"):
            assert 5 <= sum(scene_suits(industry, v, country) for v in range(len(scenes))) <= 10, (industry, country)
        assert len(set(scenes)) == len(scenes), industry
        for scene in scenes:
            assert not any(word in scene.lower() for word in banned), (industry, scene)
            assert len(scene) <= 500


@pytest.mark.parametrize(("industry", "local", "added"), [
    ("restaurant", ("Filipino", "carinderia", "sinigang", "capiz", "pancit", "halo-halo"), 6),
    ("retail", ("sari-sari", "calamansi", "pandesal"), 3), ("resort", ("nipa", "outrigger", "palm"), 7),
    ("construction", ("hollow blocks", "tropical"), 2)])
def test_businesses_only_get_scenes_that_suit_where_they_are(seeded, settings, monkeypatch, industry, local, added):
    server = FakeComfyUI()
    service = AssetService(seeded, photo_settings(settings, monkeypatch, server, size=8))
    # A library made and approved before the scenes for other countries were written: the first eight.
    monkeypatch.setattr(asset_service, "library_scenes", lambda key, size: list(range(8)))
    service.build_photo_library([industry])
    for photo in service.photos(industry=industry):
        service.review_photo(photo.id, approve=True)
    shops = [f"shop-{n}" for n in range(60)]
    before = {b: site_image(seeded, settings, industry, b, "PH").id for b in shops}
    old = {p.id: p.storage_key for p in service.photos(industry=industry)}
    assert len(set(before.values())) == 8  # Philippine businesses use all of them

    monkeypatch.undo()
    service = AssetService(seeded, photo_settings(settings, monkeypatch, server, size=8))
    assert service.build_photo_library([industry]) == {"made": added, "kept": 8, "rejected_left": 0}
    assert {p.id: p.storage_key for p in service.photos(industry=industry) if p.id in old} == old  # nothing replaced
    for photo in service.photos(industry=industry):
        service.review_photo(photo.id, approve=True)
    assert {b: site_image(seeded, settings, industry, b, "PH").id for b in shops} == before
    for country in ("US", "GB"):
        shown = {site_image(seeded, settings, industry, b, country).scene for b in shops}
        assert len(shown) == 8 and not any(word in scene for scene in shown for word in local)


def test_a_restaurant_abroad_gets_artwork_until_a_scene_that_suits_it_is_approved(seeded, settings, monkeypatch):
    service = AssetService(seeded, photo_settings(settings, monkeypatch, FakeComfyUI()))
    service.build_photo_library(["restaurant"])
    first = service.photos(industry="restaurant")[0]
    assert "Filipino" in first.scene
    service.review_photo(first.id, approve=True)
    assert site_image(seeded, settings, "restaurant", country="PH").id == first.id
    assert site_image(seeded, settings, "restaurant", country="US").mime_type == "image/svg+xml"
    assert first.review_status == "approved"  # and nobody touched it


def test_staff_review_photographs_through_the_api(client, admin_headers, seeded, settings, monkeypatch):
    service = AssetService(seeded, photo_settings(settings, monkeypatch, FakeComfyUI()))
    service.build_photo_library(["beauty"])
    overview = client.get("/api/v1/admin/photo-library", headers=admin_headers).json()
    beauty = next(i for i in overview["industries"] if i["industry"] == "beauty")
    assert beauty == {"industry": "beauty", "label": "Beauty & Wellness", "wanted": 3, "approved": 0, "pending": 3,
                      "rejected": 0}
    assert overview["photos_in_use"] is True and "Local Business" in overview["without_scenes"]

    waiting = client.get("/api/v1/admin/photo-library/photos?review_status=pending", headers=admin_headers).json()
    assert len(waiting) == 3 and waiting[0]["scene"] == photo_scenes("beauty")[0]
    picture = client.get(f"/api/v1/admin/photo-library/photos/{waiting[0]['id']}/file", headers=admin_headers)
    assert picture.status_code == 200 and picture.content == JPEG
    assert client.get(f"/api/v1/admin/photo-library/photos/{waiting[0]['id']}/file").status_code == 401

    done = client.post(f"/api/v1/admin/photo-library/photos/{waiting[0]['id']}/review", headers=admin_headers,
                       json={"decision": "approve"})
    assert done.status_code == 200 and done.json()["review_status"] == "approved"
    counts = next(i for i in client.get("/api/v1/admin/photo-library", headers=admin_headers).json()["industries"]
                  if i["industry"] == "beauty")
    assert (counts["approved"], counts["pending"]) == (1, 2)


def test_prompts_never_mention_what_the_picture_is_for():
    """With "website hero photograph for a business", Z-Image painted menus and monitors into 8 of 9 pictures."""
    banned = {"website", "hero", "banner", "business", "logo", "text", "sign", "signage", "storefront"}
    prompts = [image_prompt(industry, "hero", scene=scene)
               for industry, scenes in PHOTO_SCENES.items() for scene in scenes]
    for prompt in [*prompts, image_prompt("general", "hero")]:
        assert not banned & set(re.findall(r"[a-z]+", prompt.lower())), prompt
