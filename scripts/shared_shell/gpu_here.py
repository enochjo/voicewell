import sys

from voicewell.own_machine.hardware import NoGpu
from voicewell.own_machine.hardware.adapter import ThisMachinesHardware
from voicewell.shared.machines import this_machine

if __name__ == "__main__" and isinstance(gpu := ThisMachinesHardware(this_machine()).gpu(), NoGpu):
    sys.exit(gpu.why)
