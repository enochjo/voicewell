"""GPU startup's GPU end of the Front desk asks: it answers them in the session's own program (ADR 42)."""

import dataclasses
from typing import Protocol

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import BaseRoute, Route

from voicewell.renting.gpu_startup import HOST_PASS_ASK, HostPassAnswer


class SessionJobs(Protocol):
    """The jobs the Session app offers for the Front desk asks, handed to the GPU end by the program's startup."""

    async def give_host_pass(self) -> str:
        """A fresh Host pass, which works once."""
        ...


def gpu_end(shared_secret: str, jobs: SessionJobs) -> list[BaseRoute]:
    """The GPU end of the Front desk asks, as routes of the session's web interface.

    An ask carrying `shared_secret` is answered through its definition, the Host pass ask with the Host pass
    `jobs` gives. An ask carrying any other secret, or none, is refused with no answer and reaches no job.
    """

    async def answer_host_pass(request: Request) -> Response:
        if not HOST_PASS_ASK.carries(shared_secret, request.headers):
            return Response(status_code=401)
        return JSONResponse(dataclasses.asdict(HostPassAnswer(await jobs.give_host_pass())))

    return [Route(HOST_PASS_ASK.path, answer_host_pass, methods=[HOST_PASS_ASK.method])]
