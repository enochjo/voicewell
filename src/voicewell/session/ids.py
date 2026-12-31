from typing import NewType

__all__ = ["AudioKey", "PhraseId", "TurnId", "VoiceNumber"]

AudioKey = NewType("AudioKey", str)
PhraseId = NewType("PhraseId", int)
TurnId = NewType("TurnId", int)
VoiceNumber = NewType("VoiceNumber", int)
