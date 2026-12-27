"""Image Factory (08): asset categories, prompt builder, procedural artwork, upload validation.

Honesty policy: generated images are decorative/illustrative only (hero and
section backgrounds). They are never presented as the business's own work,
staff or premises - galleries show owner-uploaded photos exclusively.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import struct
from dataclasses import dataclass
from pathlib import Path

from app.domains.geo.countries import is_home

# Doc 08 asset categories per vertical; "hero" is the one used by Phase 2 templates.
ASSET_CATEGORIES: dict[str, tuple[str, ...]] = {
    "construction": ("hero", "service", "contact"),
    "medical": ("hero", "services", "waiting_room"),
    "resort": ("hero", "rooms", "amenities", "location"),
    "restaurant": ("hero", "dishes", "interior"),
    "default": ("hero", "service"),
}

# What each industry's library photographs show: several different scenes each (photo_scenes.json).
_SCENE_FILE = Path(__file__).with_name("photo_scenes.json")
HOME, ABROAD, EVERYWHERE = "home", "abroad", "everywhere"  # where the businesses are that a scene suits


def _read_scenes() -> dict[str, tuple[tuple[str, str], ...]]:
    """industry -> (scene, where it suits). In the file a scene for one place is {"home": "..."}."""
    return {industry: tuple((s, EVERYWHERE) if isinstance(s, str) else next((v, k) for k, v in s.items())
                            for s in scenes)
            for industry, scenes in json.loads(_SCENE_FILE.read_text(encoding="utf-8")).items()
            if not industry.startswith("_")}


_SCENES = _read_scenes()
PHOTO_SCENES: dict[str, tuple[str, ...]] = {k: tuple(s for s, _ in scenes) for k, scenes in _SCENES.items()}
# For a backend asked for one picture of an industry that has no scenes of its own.
_ANY_BUSINESS = "a welcoming small shop interior with wooden shelves, potted plants and morning daylight"


def photo_scenes(industry: str) -> tuple[str, ...]:
    """The scenes photographed for this industry. Empty: it has none, and gets artwork instead of a photograph."""
    return PHOTO_SCENES.get(industry, ())


def scene_place(industry: str | None, variant: int | None) -> str:
    """Where the businesses are that this scene (by its place in the industry's list) suits."""
    scenes = _SCENES.get(industry or "", ())
    return scenes[variant][1] if variant is not None and variant < len(scenes) else EVERYWHERE


def scene_suits(industry: str | None, variant: int | None, country: str | None) -> bool:
    """A carinderia counter is no picture of a diner in Ohio, nor a country hotel one of a beach resort in Bohol."""
    return scene_place(industry, variant) in (EVERYWHERE, HOME if is_home(country) else ABROAD)


def library_scenes(industry: str, size: int) -> list[int]:
    """Which scenes to photograph so that businesses at home and abroad each have up to `size` to choose from."""
    every = range(len(photo_scenes(industry)))
    chosen = set()
    for place in (HOME, ABROAD):
        chosen.update([v for v in every if scene_place(industry, v) in (EVERYWHERE, place)][:size])
    return sorted(chosen)


NEGATIVE_PROMPT = "text, watermark, logo, signage with words, people's faces, distorted, low quality"


@dataclass(frozen=True)
class ImageRequest:
    industry: str
    category: str
    palette: dict[str, str]
    seed: int
    width: int = 1600
    height: int = 900
    scene: str | None = None  # what a photograph should show; None: the industry's first scene that suits everywhere


@dataclass(frozen=True)
class GeneratedImage:
    data: bytes
    mime_type: str
    width: int
    height: int
    model: str


def image_prompt(industry: str, category: str, place: str | None = None, scene: str | None = None) -> str:
    """What to photograph; no business names (images are reusable across businesses).

    `place` is where the business is ("Springfield, Illinois"). The shared library's pictures are for businesses
    anywhere, so they are made without one: what a scene shows says enough about where it is.

    Describes only what the camera sees. Words about the picture's use ("website", "hero", "business") make newer
    models paint menus, buttons and monitors into it, and they ignore NEGATIVE_PROMPT."""
    scene = scene or next((s for s, where in _SCENES.get(industry, ()) if where == EVERYWHERE), _ANY_BUSINESS)
    detail = "" if category == "hero" else f", {category.replace('_', ' ')}"
    where = f", in {place}" if place else ""
    return (f"Editorial photograph of {scene}{detail}{where}. Quiet moment with nobody around. Warm, lived-in and "
            "inviting, rich natural detail, soft directional light, wide shot, shallow depth of field, full-frame "
            "camera, photorealistic.")


def asset_seed(*parts: str) -> int:
    return int.from_bytes(hashlib.sha256("|".join(parts).encode()).digest()[:4], "big")


def _hex(color: str, fallback: str) -> str:
    return color if isinstance(color, str) and color.startswith("#") and len(color) in (4, 7) else fallback


def procedural_svg(req: ImageRequest) -> GeneratedImage:
    """Deterministic abstract artwork in the template palette - zero inference cost."""
    rng = random.Random(req.seed)
    w, h = req.width, req.height
    primary = _hex(req.palette.get("primary", ""), "#1d4ed8")
    accent = _hex(req.palette.get("accent", ""), "#0f172a")
    surface = _hex(req.palette.get("surface", ""), "#f5f7fa")
    shapes = []
    for i in range(7):  # soft orbs
        r = rng.randint(h // 6, h // 2)
        shapes.append(
            f'<circle cx="{rng.randint(0, w)}" cy="{rng.randint(0, h)}" r="{r}" '
            f'fill="{primary if i % 2 else surface}" opacity="{rng.uniform(0.08, 0.22):.2f}"/>'
        )
    for layer in range(3):  # flowing waves
        amp, phase, base = rng.randint(30, 90), rng.uniform(0, math.tau), h * (0.55 + 0.13 * layer)
        points = " ".join(
            f"L{x},{base + amp * math.sin(x / w * math.tau * (1 + layer * 0.5) + phase):.1f}"
            for x in range(0, w + 40, 40)
        )
        shapes.append(f'<path d="M0,{h} {points} L{w},{h} Z" fill="{primary}" opacity="{0.18 + layer * 0.12:.2f}"/>')
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
        f'preserveAspectRatio="xMidYMid slice" role="img" aria-hidden="true">'
        f'<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0" stop-color="{accent}"/><stop offset="1" stop-color="{primary}"/></linearGradient></defs>'
        f'<rect width="{w}" height="{h}" fill="url(#g)"/>{"".join(shapes)}</svg>'
    )
    return GeneratedImage(svg.encode(), "image/svg+xml", w, h, "procedural-v1")


# --- Upload validation ------------------------------------------------------------------------
UPLOAD_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
EXTENSIONS = {**{v: k for k, v in UPLOAD_TYPES.items()}, "svg": "image/svg+xml"}


def sniff_image(data: bytes) -> str | None:
    """Identify raster images by magic bytes. SVG uploads are refused (script injection risk)."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def image_dimensions(data: bytes, mime: str) -> tuple[int | None, int | None]:
    try:
        if mime == "image/png":
            return struct.unpack(">II", data[16:24])
        if mime == "image/jpeg":
            i = 2
            while i < len(data):
                marker, length = data[i + 1], struct.unpack(">H", data[i + 2: i + 4])[0]
                if marker in (0xC0, 0xC1, 0xC2):
                    h, w = struct.unpack(">HH", data[i + 5: i + 9])
                    return w, h
                i += 2 + length
    except (struct.error, IndexError):
        pass
    return None, None
