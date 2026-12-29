from typing import NewType

__all__ = ["AudioKey", "TurnId", "VoiceNumber"]

AudioKey = NewType("AudioKey", str)
TurnId = NewType("TurnId", int)
VoiceNumber = NewType("VoiceNumber", int)
