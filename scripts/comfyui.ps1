# Start the local ComfyUI server that makes website photographs (docs/COMFYUI.md).
#   powershell -ExecutionPolicy Bypass -File scripts\comfyui.ps1 [-Dir D:\ComfyUI] [-Port 8188]
param([string]$Dir = "D:\ComfyUI", [int]$Port = 8188)
$python = Join-Path $Dir ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { Write-Error "ComfyUI not found in $Dir. See docs\COMFYUI.md to install it."; exit 1 }
# ComfyUI has no login, so it listens on this computer only. --offline keeps paid cloud nodes out.
& $python (Join-Path $Dir "main.py") --listen 127.0.0.1 --port $Port --offline --disable-auto-launch
