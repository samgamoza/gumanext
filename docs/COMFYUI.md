# Website photographs with ComfyUI

By default, sites get abstract artwork in their template's colors. With ComfyUI running, the hero gets a photograph
made on your own graphics card, at no cost per image. Images are decorative only and are never presented as the
business's own work, staff or premises (ADR-14).

## Run it

```powershell
powershell -ExecutionPolicy Bypass -File scripts\comfyui.ps1
```

Then set `IMAGE_BACKEND=comfyui` in `.env` and restart the API and the worker. New sites use photographs at once.
Existing sites keep their artwork until they are regenerated.

Each industry gets `IMAGE_LIBRARY_VARIANTS` (3) photographs, made the first time a site needs them and reused after
that. If ComfyUI is off or fails, the site is still built, with the artwork.

| Setting | Default | |
|---|---|---|
| `IMAGE_BACKEND` | `procedural` | `comfyui` turns photographs on |
| `COMFYUI_URL` | `http://127.0.0.1:8188` | In Docker: `COMPOSE_COMFYUI_URL`, default `http://host.docker.internal:8188` |
| `COMFYUI_WORKFLOW` | built-in Z-Image-Turbo | Path to another workflow file |
| `COMFYUI_TIMEOUT_SECONDS` | `600` | Per image, including time in ComfyUI's queue |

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
