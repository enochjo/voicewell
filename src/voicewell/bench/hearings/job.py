"""Remaking hearings' settings (ADR 155): run.py rents a GPU through Renting with them, on a Card the Card rule allows
(ADR 161), sending job.sh as what it runs."""

from datetime import timedelta

# ── Your settings ────────────────────────────────────────────────────────────────────────────────────────────────
# fmt: off
NAME = "remake-hearings"    # the GPU's name on RunPod
TIME = timedelta(hours=2)   # the GPU deletes itself this long after it starts, finished or not (ADR 161)
# fmt: on
# ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────
