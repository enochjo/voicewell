"""The command scripts/bench watch, and watching one Test clip with its outside services handed in, which tests call
(spec #615)."""

import asyncio
import contextlib
import dataclasses
import os
import socket
import sys
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import uvicorn
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from voicewell.bench.checkout import Checkout
from voicewell.bench.clip_set import (
    SCENARIOS,
    TEST_CLIP_SET,
    AnswerLine,
    QuickLook,
    RecordingClock,
    open_test_clip_set,
)
from voicewell.bench.command_line import ON_THE_MAC, parser
from voicewell.bench.from_settings import claude_from_settings, mac_from_settings
from voicewell.bench.hearings import AS_HEARD, AsHeard, Translating
from voicewell.bench.mac import Mac, when_said
from voicewell.bench.scoring import (
    ERASURE,
    FINAL_SLOWEST,
    FINAL_TYPICAL,
    FIRST_SHOWN_SLOWEST,
    FIRST_SHOWN_TYPICAL,
    HEADLINE,
    TRANSLATION_CLOSENESS,
    Measure,
    ToPlay,
    TranslatingWithReferences,
    playing_here,
)
from voicewell.bench.stopped import Stopped
from voicewell.hearing.candidates import CANDIDATES, TODAY, Candidate
from voicewell.phone_link import as_sent
from voicewell.played_table import TODAYS_BUBBLE_DIALS
from voicewell.startups import log_to_output

# The Watching page, built by scripts/bench watch before it serves it, apart from the Phone page's build (ADR 158).
PAGE = Path(__file__).parent / "page" / "dist"
# About how long one English Test clip takes to play on the Mac, for the page's wait: the Quick look of run
# 2026-12-07-113238 played its 12 clips in 178 s, about 15 s each, rounded up.
SECONDS_EACH = 20
# About how long one Korean Test clip takes, its translations really taking their time: the translated Quick looks of
# runs 2026-12-07-105626 and 2026-12-07-110917 played their 3 clips in 726 s and 753 s, about 245 s each, rounded up.
KOREAN_SECONDS_EACH = 250
# The Measures the page shows at its top (spec #615).
SHOWN: tuple[Measure, ...] = (HEADLINE, FIRST_SHOWN_TYPICAL, FIRST_SHOWN_SLOWEST, FINAL_TYPICAL, FINAL_SLOWEST, ERASURE)


@dataclass(frozen=True)
class ToWatch:
    """The Test clip of `quick_look` named `clip`, from `candidate`'s Recorded hearings, read as heard, or translated
    live as a translated Bench run reads it, `quick_look` then being a translated one."""

    quick_look: QuickLook
    clip: str
    candidate: Candidate = TODAY
    reading: AsHeard | TranslatingWithReferences = AS_HEARD


@dataclass(frozen=True)
class PhoneToWatch:
    """A Phone by `name`, its Recording's file, where the session's moments fall in that Recording, and every message
    it received, each as sent, with when it arrived, in seconds on the session's clock, in arrival order."""

    name: str
    recording: Path
    recording_clock: RecordingClock
    # As JSON, as the page reads it.
    received: tuple[tuple[float, dict[str, Any]], ...]


@dataclass(frozen=True)
class Watched:
    """What to watch of the Test clip `name`: each of its Phones, Phone 1 first, its Answer key, on Phone 1's clock,
    which is the session's, and the Measures shown, as a Bench run scores this clip."""

    name: str
    phones: tuple[PhoneToWatch, ...]
    answer_key: tuple[AnswerLine, ...]
    measures: dict[Measure, float | None]


def watch(mac: Mac, to_watch: ToWatch, checkout: Checkout) -> Watched:
    """Plays the Test clip as a Bench run plays it, in this process, with this checkout's code, keeping nothing.

    A run plays its clips in order as one Group, so the Quick look's clips before this one play first, unwatched, and
    it is played as a run would play it. Never rents a GPU, and stops as a Bench run does when a translated reading's
    first, small translation fails, or a Recorded hearing is missing or refuses to replay. Takes turns with Bench runs
    on the Mac."""
    translated = isinstance(to_watch.reading, TranslatingWithReferences)
    shown = (*SHOWN, TRANSLATION_CLOSENESS) if translated else SHOWN
    # Only this clip's Translation closeness is made ready, as a translated run makes each clip's.
    to_play = ToPlay(to_watch.quick_look, to_watch.reading, to_watch.candidate)
    playing = playing_here(mac, to_play, checkout, [to_watch.clip])
    turn = mac.turn(checkout.checked_out().branch, when_said(mac.clock.now()))
    # Closed as soon as the clip is played, so the turn ends then and no later clip plays. The page asks only for a
    # clip of the Quick look, so one is always found.
    with contextlib.closing(playing.played_back(turn)) as played:
        clip, played_back = next((clip, back) for clip, back in played if clip.name == to_watch.clip)
        received = played_back.played.received
        phones = tuple(
            PhoneToWatch(
                name,
                phone.file,
                phone.recording_clock,
                tuple((each.at, as_sent(each.message)) for each in received[name]),
            )
            for name, phone in clip.phones.items()
        )
        result = playing.scored(clip, played_back)
        return Watched(clip.name, phones, clip.answer_key, {measure: result[measure] for measure in shown})


def watching_page(
    mac: Mac, quick_look: QuickLook, candidate: Candidate, checkout: Checkout, translating: TranslatingWithReferences
) -> Starlette:
    """The Watching page and what it asks for: the Quick look's clips, by Scenario, and the translated Quick look's in
    Korean, read by `translating`, with about how long each takes to play; a clip played, as what to watch; and a
    Phone's Recording, which the browser streams."""
    order = [clip for clips in quick_look.test_clips.values() for clip in clips]
    clips = {clip.name: clip for clip in order}
    in_korean = QuickLook(quick_look.test_clip_set, translated=True)
    korean_order = [clip.name for clips in in_korean.test_clips.values() for clip in clips]

    async def listed(_request: Request) -> Response:
        return JSONResponse(
            [
                {
                    "scenario": clip.scenario,
                    "name": clip.name,
                    "korean": False,
                    "wait_seconds": SECONDS_EACH * (place + 1),
                }
                for place, clip in enumerate(order)
            ]
            + [
                {
                    "scenario": clips[name].scenario,
                    "name": name,
                    "korean": True,
                    "wait_seconds": KOREAN_SECONDS_EACH * (place + 1),
                }
                for place, name in enumerate(korean_order)
            ]
        )

    async def played(request: Request) -> Response:
        name = request.path_params["clip"]
        korean = request.query_params.get("in") == "korean"
        if name not in (korean_order if korean else clips):
            return PlainTextResponse(f"{name} isn't one of the Quick look's Test clips", 404)
        to_watch = ToWatch(in_korean, name, candidate, translating) if korean else ToWatch(quick_look, name, candidate)
        try:
            watched = await run_in_threadpool(watch, mac, to_watch, checkout)
        except Stopped as stopped:
            return PlainTextResponse(str(stopped), 409)
        # shortcut: this JSON's shape is written by hand here and again in page/watching.tsx, not generated as the
        # Phone link's browser half is (ADR 111); generate both from one definition if it grows or drifts.
        return JSONResponse(
            {
                "name": watched.name,
                "phones": [
                    {
                        "name": phone.name,
                        "recording": f"/recordings/{watched.name}/{phone.name}",
                        "received": [{"at": at, "message": message} for at, message in phone.received],
                        "recording_at_session_start": phone.recording_clock.at_session_start,
                        "recording_seconds_per_session_second": phone.recording_clock.seconds_per_session_second,
                    }
                    for phone in watched.phones
                ],
                "answer_key": [dataclasses.asdict(line) for line in watched.answer_key],
                "measures": [
                    measure.said(value) + ("" if measure.limit is None else f"; {measure.held_said(value)}")
                    for measure, value in watched.measures.items()
                ],
            }
        )

    async def recording(request: Request) -> Response:
        clip = clips.get(request.path_params["clip"])
        phone = clip.phones.get(request.path_params["phone"]) if clip else None
        return PlainTextResponse("No such Recording", 404) if phone is None else FileResponse(phone.file)

    return Starlette(
        routes=[
            Route("/clips", listed),
            Route("/watch/{clip}", played, methods=["POST"]),
            Route("/recordings/{clip}/{phone}", recording),
            Mount("/", StaticFiles(directory=PAGE, html=True)),
        ]
    )


def main() -> None:
    """scripts/bench watch: serves the Watching page on the Mac alone and opens it in the browser, until stopped."""
    log_to_output(ON_THE_MAC)
    given = parser(candidate=True).parse_args()
    mac, checkout = mac_from_settings(os.environ)
    try:
        quick_look = QuickLook(open_test_clip_set(SCENARIOS, TEST_CLIP_SET, mac.shelf, mac.local_copies))
    except Stopped as stopped:
        sys.exit(str(stopped))
    # Asks Claude nothing until a clip is played in Korean.
    haiku, opus = claude_from_settings(os.environ)
    korean = TranslatingWithReferences(Translating(haiku, mac.clock, TODAYS_BUBBLE_DIALS), opus)
    page = watching_page(mac, quick_look, CANDIDATES[given.candidate], checkout, korean)
    listening = socket.create_server(("127.0.0.1", 0))
    address = f"http://127.0.0.1:{listening.getsockname()[1]}/"
    print(f"Watching at {address}. Ctrl-C stops it.", flush=True)
    webbrowser.open(address)
    asyncio.run(uvicorn.Server(uvicorn.Config(page, lifespan="off", log_level="warning")).serve(sockets=[listening]))
