import asyncio
from collections.abc import Mapping, MutableMapping

import pytest
from results import COULDNT_RUN

from voicewell.faked_voicewell.browser import ENGINES, Engine, browser_phone
from voicewell.faked_voicewell.held_phone import NoPhone
from voicewell.test_faked_voicewell.conversing import Followed, Follows, Watched, conversing

type _Went = Mapping[Engine, Mapping[str, Watched] | BaseException]


@pytest.fixture(scope="session", params=ENGINES)
def engine(request: pytest.FixtureRequest) -> Engine:
    named: Engine = request.param
    return named


@pytest.fixture(scope="session")
def followed_in_each_engine() -> dict[str, _Went]:
    return {}


@pytest.fixture
def followed(
    engine: Engine, request: pytest.FixtureRequest, followed_in_each_engine: MutableMapping[str, _Went]
) -> Followed:
    async def on(engine: Engine, follows: Follows) -> Mapping[str, Watched]:
        async with browser_phone(engine, dots_per_px=1) as phone, conversing(phone) as conversation:
            return await follows(conversation)

    async def side_by_side(follows: Follows) -> _Went:
        went = await asyncio.gather(*(on(engine, follows) for engine in ENGINES), return_exceptions=True)
        return dict(zip(ENGINES, went, strict=True))

    def watched(follows: Follows) -> Mapping[str, Watched]:
        test = request.function.__name__
        if test not in followed_in_each_engine:
            followed_in_each_engine[test] = asyncio.run(side_by_side(follows))
        match followed_in_each_engine[test][engine]:
            case NoPhone() as told:
                pytest.exit(str(told), returncode=COULDNT_RUN)
            case BaseException() as failed:
                raise failed
            case seen:
                return seen

    return watched
