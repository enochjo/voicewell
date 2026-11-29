"""The CPU cores this machine really offers hearing, as the process and its container limit them."""

import math
from pathlib import Path


def cores_offered(affinity: int, cgroups: Path) -> int:
    """The whole cores the process may use: the fewest of `affinity`, the cores it may run on, and every container
    CPU limit kept under `cgroups`, the folder the machine mounts its cgroups at, in cgroup v2's layout or v1's.
    A limit of part of a core counts as the whole cores below it."""
    limits = [affinity]
    # cgroup v2: "<quota> <period>", or "max <period>" for no limit.
    for v2 in cgroups.glob("cpu.max"):
        quota, period = v2.read_text().split()
        if quota != "max":
            limits.append(math.floor(int(quota) / int(period)))
    # cgroup v1: a folder for each set of controllers holding the cpu one; a quota of -1 is no limit.
    for v1 in cgroups.glob("*/cpu.cfs_quota_us"):
        microseconds = int(v1.read_text())
        if microseconds > 0:
            limits.append(math.floor(microseconds / int((v1.parent / "cpu.cfs_period_us").read_text())))
    return min(limits)
