from collections.abc import Mapping
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from voicewell.front_desk.credits.cents import Cents
from voicewell.shared.desk_link import HAIKU

__all__ = ["PRICES", "ModelPrice", "TokensCost"]


@dataclass(frozen=True)
class TokensCost:
    input: Cents
    output: Cents

    @property
    def total(self) -> Cents:
        return self.input + self.output


@dataclass(frozen=True)
class ModelPrice:
    name: str
    input_dollars: Decimal
    output_dollars: Decimal

    def cost_of(self, input_tokens: int, *, output_tokens: int) -> TokensCost:
        tokens_in = _tokens_cents(input_tokens, self.input_dollars)
        tokens_out = _tokens_cents(output_tokens, self.output_dollars)
        into = Cents.rounded(tokens_in, ROUND_HALF_UP)
        return TokensCost(into, Cents.rounded(tokens_in + tokens_out, ROUND_HALF_UP) - into)


PRICES: Mapping[str, ModelPrice] = {
    HAIKU: ModelPrice("Haiku 5.5", Decimal("0.10"), Decimal("0.50")),
}


def _tokens_cents(tokens: int, dollars_per_million: Decimal) -> Decimal:
    return tokens * dollars_per_million * 100 / 1_000_000
