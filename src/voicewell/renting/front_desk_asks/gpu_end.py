"""The GPU end of the Front desk asks: it answers them in the session's own program (ADRs 131 and 111)."""

from starlette.routing import BaseRoute

from voicewell.phone_link import answering
from voicewell.renting.front_desk_asks import FRONT_DESK_ASKS, SessionJobs, carries


def gpu_end(shared_secret: str, jobs: SessionJobs) -> list[BaseRoute]:
    """The GPU end of every Front desk ask, as routes of the session's web interface.

    An ask carrying `shared_secret` is answered through its definition, with what the job in `jobs` its definition
    names gives. An ask carrying any other secret, or none, is refused with no answer and reaches no job.
    """
    return answering(FRONT_DESK_ASKS, jobs, lambda request: carries(shared_secret, request.headers))
