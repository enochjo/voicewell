from dataclasses import dataclass, replace
from decimal import Decimal

from voicewell.front_desk.credits.model_prices import ModelPrice
from voicewell.hosting import page_asks
from voicewell.shared.speech_models import SpeechModels

__all__ = ["OldReceipt"]


@dataclass(frozen=True)
class Receipt(page_asks.Receipt):
    speech_models: SpeechModels | None = None
    input_cost: str = ""
    output_cost: str = ""

    def shown(self) -> page_asks.Receipt:
        price = ModelPrice(self.translator, self._dollars(self.input_price), self._dollars(self.output_price))
        tokens = price.cost_of(self.input_tokens, output_tokens=self.output_tokens)
        return replace(self, input_cost=str(tokens.input), output_cost=str(tokens.output))

    @staticmethod
    def _dollars(price: str) -> Decimal:
        return Decimal(price.removeprefix("$"))


type OldReceipt = Receipt
