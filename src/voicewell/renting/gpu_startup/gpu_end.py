"""GPU startup's GPU end of the Front desk asks: it answers them in the session's own program (ADR 42)."""

from typing import Any

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import BaseRoute, Route

from voicewell.renting.gpu_startup import FRONT_DESK_ASKS, FrontDeskAsk, SessionJobs


def gpu_end(shared_secret: str, jobs: SessionJobs) -> list[BaseRoute]:
    """The GPU end of every Front desk ask, as routes of the session's web interface.

    An ask carrying `shared_secret` is answered through its definition, with what the job in `jobs` its definition
    names gives. An ask carrying any other secret, or none, is refused with no answer and reaches no job.
    """

    def route(front_desk_ask: FrontDeskAsk[Any]) -> Route:
        async def answer(request: Request) -> Response:
            if not front_desk_ask.carries(shared_secret, request.headers):
                return Response(status_code=401)
            return JSONResponse(front_desk_ask.written(await front_desk_ask.answered_by(jobs)))

        return Route(front_desk_ask.path, answer, methods=[front_desk_ask.method])

    return [route(front_desk_ask) for front_desk_ask in FRONT_DESK_ASKS]
