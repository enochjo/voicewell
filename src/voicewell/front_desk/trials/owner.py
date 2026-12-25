import re

from voicewell.front_desk.trials.hosts import Hosts
from voicewell.front_desk.trials.on_a_gpu import MadeUpSessions


class Owner:
    def __init__(self, sessions: MadeUpSessions, hosts: Hosts) -> None:
        self._sessions = sessions
        self._hosts = hosts
        self._voicewell = sessions.voicewell
        self._story = sessions.story
        self._clock = sessions.story.clock
        self._luck = sessions.luck
        self._random = sessions.luck.random

    async def spends_the_evening(self) -> None:
        while True:
            await self._clock.sleep(self._random.expovariate(1 / 900))
            if self._luck.calm:
                return
            match self._random.choice(("gift", "cap", "end", "look")):
                case "gift":
                    if (host := self._random.choice(self._hosts.every)).sign_in:
                        self._hosts.gift(host, self._random.choice((5, 50, 500)))
                case "cap":
                    self._voicewell.owner_runs("cap", str(self._random.randint(1, 5)))
                case "end":
                    self._ends_one()
                case "look":
                    self._looks()

    def _looks(self) -> None:
        self._voicewell.owner_runs("accounts")
        self._voicewell.owner_runs("voices")
        try:
            self._voicewell.owner_runs("log")
        except SystemExit as told:
            self._story.tell(f"the owner is told: {told}")

    def _ends_one(self) -> None:
        listed = re.findall(r"Session (\d+): (.*), hosted by (\S+), started", self._voicewell.owner_runs("sessions"))
        if not listed:
            return
        number, group, email = self._random.choice(listed)
        started = [
            one for one in self._sessions.by_key.values() if (one.group, one.host.person.email) == (group, email)
        ]
        if all(one.hosted for one in started):
            self._voicewell.owner_runs("end", number)
            started[-1].end_asked_at = started[-1].end_asked_at or self._clock.now()
            started[-1].end_answered_at = started[-1].end_answered_at or self._clock.now()
            self._story.tell(f"the owner ends session {number}, of {group}")
