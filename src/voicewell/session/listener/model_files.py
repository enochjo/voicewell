import httpx2
from huggingface_hub import snapshot_download

__all__ = ["model_folder"]

_NEEDED = ("*.json", "*.jinja", "model.safetensors")


def model_folder(name: str, *, revision: str) -> str:
    try:
        return snapshot_download(name, revision=revision, allow_patterns=list(_NEEDED))
    except (httpx2.HTTPError, RuntimeError) as failed:
        raise OSError(f"{name} couldn't be downloaded: {failed}") from failed
