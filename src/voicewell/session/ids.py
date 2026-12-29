from typing import NewType

__all__ = ["TurnId", "VoiceNumber"]

TurnId = NewType("TurnId", int)
VoiceNumber = NewType("VoiceNumber", int)
