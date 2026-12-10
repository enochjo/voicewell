"""Remaking hearings' settings (ADR 155): run.py turns them into RunPod's request for a GPU, sending job.sh as what it runs."""

from datetime import timedelta

# ── Your settings ────────────────────────────────────────────────────────────────────────────────────────────────
# fmt: off
NAME = "remake-hearings"    # the GPU's name on RunPod
CARD = "NVIDIA RTX A5000"   # the kind of GPU to rent
TIME = timedelta(hours=1)   # the GPU deletes itself this long after it starts, finished or not (ADR 144)
WAIT = timedelta(hours=12)  # how long RunPod keeps our place in line while the Card is busy (30 days at most), guessed
# fmt: on
# ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────
