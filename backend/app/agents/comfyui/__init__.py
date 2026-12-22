"""ComfyUI image backend (08): run a workflow on a ComfyUI server and fetch the picture.

A workflow is a file exported from ComfyUI with "Export (API)". These strings in its inputs are filled in per image:
`{{prompt}}`, `{{negative_prompt}}`, `{{width}}`, `{{height}}`, `{{seed}}`. Anything else (model, steps, sampler) is the
workflow's own business, so changing models means changing the file, not this code. The file name identifies the
model in the asset library: a new name gets fresh images instead of reusing the old model's.

ComfyUI has no login: keep it on this machine or a private network.
"""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Any

import httpx

from app.domains.website_factory.images import (
    NEGATIVE_PROMPT,
    GeneratedImage,
    ImageRequest,
    image_dimensions,
    image_prompt,
    sniff_image,
)

DEFAULT_WORKFLOW = Path(__file__).with_name("z-image-turbo.json")
SIZE_STEP = 16  # diffusion models work on blocks of pixels
JPEG_QUALITY = 85  # a 1600px hero lands around 150-300 KB


class ComfyUIError(RuntimeError):
    pass


def fill_workflow(node: Any, values: dict[str, Any]) -> Any:
    """Replace placeholders. A string that is only a placeholder takes the value's own type (numbers stay numbers)."""
    if isinstance(node, dict):
        return {k: fill_workflow(v, values) for k, v in node.items()}
    if isinstance(node, list):
        return [fill_workflow(v, values) for v in node]
    if isinstance(node, str):
        for key, value in values.items():
            token = f"{{{{{key}}}}}"
            if node == token:
                return value
            node = node.replace(token, str(value))
    return node


class ComfyUIImageGenerator:
    name = "comfyui"

    def __init__(self, base_url: str, workflow: Path | None = None, timeout: float = 600.0, poll_seconds: float = 1.0,
                 transport: httpx.BaseTransport | None = None) -> None:
        self.workflow = Path(workflow or DEFAULT_WORKFLOW)
        self.library_style = self.workflow.stem.lower()
        self.timeout = timeout
        self.poll_seconds = poll_seconds
        self._base_url = base_url.rstrip("/")
        self._transport = transport
        self._client: httpx.Client

    def generate(self, req: ImageRequest) -> GeneratedImage:
        # A connection per picture: the generator is reused for a whole library, minutes apart.
        with httpx.Client(base_url=self._base_url, timeout=httpx.Timeout(30.0, connect=5.0),
                          transport=self._transport) as self._client:
            job_id = self._submit(req)
            data = self._fetch(self._wait(job_id))
        mime = sniff_image(data)
        if mime is None:
            raise ComfyUIError("ComfyUI returned an unsupported image format")
        width, height = image_dimensions(data, mime)
        return GeneratedImage(data, mime, width or req.width, height or req.height, self.library_style)

    def _submit(self, req: ImageRequest) -> str:
        job_id = str(uuid.uuid4())
        graph = fill_workflow(json.loads(self.workflow.read_text(encoding="utf-8")), {
            "prompt": image_prompt(req.industry, req.category, scene=req.scene), "negative_prompt": NEGATIVE_PROMPT,
            "width": req.width // SIZE_STEP * SIZE_STEP, "height": req.height // SIZE_STEP * SIZE_STEP,
            "seed": req.seed,
        })
        response = self._client.post("/prompt", json={"prompt": graph, "prompt_id": job_id})
        if response.status_code == 400:  # a missing model file or node: say which, not just "400"
            raise ComfyUIError(f"ComfyUI rejected the workflow {self.workflow.name}: {response.text[:800]}")
        response.raise_for_status()
        return response.json()["prompt_id"]

    def _wait(self, job_id: str) -> dict[str, str]:
        """Poll until the job is done; returns the first image's reference."""
        deadline = time.monotonic() + self.timeout
        while time.monotonic() < deadline:
            response = self._client.get(f"/history/{job_id}")
            response.raise_for_status()
            job = response.json().get(job_id)
            if job is not None:
                images = [i for output in job.get("outputs", {}).values() for i in output.get("images", [])]
                if images:
                    return images[0]
                messages = (job.get("status") or {}).get("messages", [])
                errors = [m[1].get("exception_message", "").strip() for m in messages if m[0] == "execution_error"]
                raise ComfyUIError(f"ComfyUI produced no image: {'; '.join(errors) or 'the workflow saves none'}"[:800])
            time.sleep(self.poll_seconds)
        self._client.post(f"/api/jobs/{job_id}/cancel")  # don't leave it holding the GPU
        raise ComfyUIError(f"ComfyUI did not finish within {self.timeout:.0f}s")

    def _fetch(self, ref: dict[str, str]) -> bytes:
        # Re-encoded by ComfyUI: small enough for a web page, and without the prompt it embeds in its PNGs.
        response = self._client.get("/view", params={
            "filename": ref["filename"], "subfolder": ref.get("subfolder", ""), "type": ref.get("type", "output"),
            "preview": f"jpeg;{JPEG_QUALITY}"})
        response.raise_for_status()
        return response.content
