"""Stage 2's job file, like an sbatch script's settings: the only place stage 2's settings live (ADR 153); run.py turns
them into RunPod's request for a GPU."""

from datetime import timedelta

# ── Your settings ────────────────────────────────────────────────────────────────────────────────────────────────
NAME = "remake-hearings"
TIME = timedelta(hours=1)  # the GPU deletes itself this long after it starts, finished or not
CARDS = ["NVIDIA RTX A5000", "NVIDIA RTX A4500"]  # first choice first
WAIT = timedelta(hours=12)  # how long RunPod keeps our place in line when no Card is free (30 days at most)
# ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────
