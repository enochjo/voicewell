from typing import override

import torch

_LARGEST = 127
_SCALE_GUARD = 1e-12


def put_in_eight_bits(model: torch.nn.Module) -> None:
    holders = [holder for holder in model.modules() if not isinstance(holder, torch.nn.Linear)]
    for holder in holders:
        for name, layer in list(holder.named_children()):
            if isinstance(layer, torch.nn.Linear):
                setattr(holder, name, _EightBitLinear(layer))


class _EightBitLinear(torch.nn.Module):
    weight: torch.Tensor
    scale: torch.Tensor

    def __init__(self, layer: torch.nn.Linear) -> None:
        super().__init__()
        weight = layer.weight.detach().float()
        scale = weight.abs().amax(dim=1).clamp(min=_SCALE_GUARD) / _LARGEST
        self.register_buffer("weight", (weight / scale[:, None]).round().to(torch.int8))
        self.register_buffer("scale", scale.to(layer.weight.dtype))
        self.bias: torch.Tensor | None = layer.bias

    @override
    def forward(self, heard: torch.Tensor) -> torch.Tensor:
        written = torch.nn.functional.linear(heard, self.weight.to(heard.dtype)) * self.scale
        return written if self.bias is None else written + self.bias
