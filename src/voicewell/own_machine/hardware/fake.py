from voicewell.own_machine.hardware import Gpu, NoGpu


class FakeHardware:
    def __init__(self, gpu: Gpu | NoGpu) -> None:
        self._gpu = gpu

    def gpu(self) -> Gpu | NoGpu:
        return self._gpu
