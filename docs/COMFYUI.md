# Website photographs with ComfyUI

By default, sites get abstract artwork in their template's colors. With ComfyUI, the hero can be a photograph made
on your own graphics card, at no cost per image, once a person has approved it. Images are decorative only and are never presented as the
business's own work, staff or premises (ADR-14).

## Run it

```powershell
powershell -ExecutionPolicy Bypass -File scripts\comfyui.ps1
```

Then set `IMAGE_BACKEND=comfyui` in `.env` and restart the API and the worker.

## The photo library

A site never gets a photograph straight from the model. Photographs are made ahead of time, a person looks at
each one, and only approved ones are used.

1. **Make them.** With ComfyUI running:

   ```bash
   python -m app.cli photo-library                      # every industry
   python -m app.cli photo-library --industry dental    # one industry
   ```

   Each industry gets `PHOTO_LIBRARY_SIZE` (8) photographs to choose from in the Philippines and as many elsewhere,
   one per scene written for it in `backend/app/domains/website_factory/photo_scenes.json`. Most scenes suit both.
   Running it again only makes what is missing.

2. **Review them.** In the staff console, **Photo library** shows each photograph beside its industry and what it
   was asked to show. Approve the good ones and reject the rest.

3. **Replace the rejects.** `python -m app.cli photo-library --redo-rejected` makes each rejected scene again from
   a new random seed. Review those too.

What a site gets:

* An approved photograph of **its own industry**. The same business always gets the same one.
* One that suits **where it is**. A carinderia counter or a beach with outrigger boats is only for businesses in the
  Philippines (`"home"` in `photo_scenes.json`), a country hotel only for those elsewhere (`"abroad"`).
* If its industry has no approved photograph that suits, the abstract artwork. It never gets another industry's photograph,
  and never one that is waiting or rejected.
* If we are not sure what the business is, the artwork. A business whose industry was only guessed from a vague
  word in its name ("... Clinic", "... Trading"), or not matched at all, falls below
  `PHOTO_MIN_INDUSTRY_CONFIDENCE` and gets no photograph: one of the wrong trade is worse than none.
* Building a site never calls ComfyUI, so a slow or stopped graphics card cannot hold up site generation.

Rejecting a photograph that is already on sites stops new use; those sites keep it until they are regenerated.

### Adding an industry

Add the industry's key to `photo_scenes.json` with 5 to 10 scenes, run the command for it, and review. Write
`{"home": "..."}` or `{"abroad": "..."}` for a scene that suits only one of them, and add new scenes at the end: a
photograph is stored by its scene's place in the list, so moving or removing one mixes up those already made. Each scene
must be a different picture and describe only what a camera would see: no people, no readable text, and no word
for what the picture is for ("website", "banner"), which makes the model paint screens and menus. A test checks
these rules. An industry with no entry simply gets artwork.

| Setting | Default | |
|---|---|---|
| `IMAGE_BACKEND` | `procedural` | `comfyui` turns photographs on |
| `COMFYUI_URL` | `http://127.0.0.1:8188` | In Docker: `COMPOSE_COMFYUI_URL`, default `http://host.docker.internal:8188` |
| `COMFYUI_WORKFLOW` | built-in Z-Image-Turbo | Path to another workflow file |
| `COMFYUI_TIMEOUT_SECONDS` | `600` | Per image, including time in ComfyUI's queue |
| `PHOTO_LIBRARY_SIZE` | `8` | Photographs an industry has to choose from, at home and abroad (at most one per scene written for it) |
| `PHOTO_MIN_INDUSTRY_CONFIDENCE` | `0.7` | How sure of a business's industry before it gets a photograph. 0.9+: the listing named it. 0.7: one clear word in its name. 0.65: only a vague word. Raise to `0.9` to use photographs only where the listing named the industry |

**ComfyUI has no login.** Keep it on this computer or a private network; never expose its port to the internet.

## Install

```powershell
git clone --depth 1 https://github.com/Comfy-Org/ComfyUI.git D:\ComfyUI
cd D:\ComfyUI
python -m venv .venv
.venv\Scripts\python -m pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu130
.venv\Scripts\python -m pip install -r requirements.txt
```

Download from [Comfy-Org/z_image_turbo](https://huggingface.co/Comfy-Org/z_image_turbo/tree/main/split_files)
(Z-Image-Turbo is Apache-2.0):

| File | Folder under `D:\ComfyUI\models` | Size |
|---|---|---|
| `z_image_turbo_int8_convrot.safetensors` | `diffusion_models` | 6.2 GB |
| `qwen_3_4b_fp8_mixed.safetensors` | `text_encoders` | 5.6 GB |
| `ae.safetensors` | `vae` | 0.3 GB |

## Use another model

Build the workflow in ComfyUI, then **Export (API)**. In the file, put `{{prompt}}`, `{{negative_prompt}}`,
`{{width}}`, `{{height}}` and `{{seed}}` where those values go, and set `COMFYUI_WORKFLOW` to its path. The file name is
the model's name in the image library, so a new name makes new images. Check the model's license allows commercial use.
