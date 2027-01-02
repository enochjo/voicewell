from huggingface_hub import hf_hub_download

__all__ = ["voiceprint_file"]

_MODEL = "Wespeaker/wespeaker-voxceleb-resnet34-LM"
_MODEL_REVISION = "f0c48c298fd835726c27956a5d617bad7115627e"


def voiceprint_file() -> str:
    return hf_hub_download(_MODEL, "avg_model", revision=_MODEL_REVISION)
