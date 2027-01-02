import sqlite3
from contextlib import closing
from dataclasses import dataclass, replace

from voicewell.front_desk.faked import members_in
from voicewell.front_desk.website import asks
from voicewell.hosting import page_asks
from voicewell.hosting.groups import Group
from voicewell.shared.desk_link import EnrolledVoice, VoiceForgotten, VoiceId
from voicewell.shared.wire import written
from voicewell.test_front_desk.evening import ANN, BOB, FIRST, SECOND, Page, Voicewell, on_an_evening, voices_shown_to

ANN_LATER = replace(ANN, voiceprint=(0.75, 0.5))
CHO = replace(BOB, id=VoiceId("cho"), name="Cho")


async def says_whose_voice(page: Page, group: Group, voice: EnrolledVoice, *, mine: bool) -> None:
    await page.ask(asks.SAY_WHOSE_VOICE, asks.SayWhoseVoice(page.sign_in, group.id, voice.id, mine))


async def deletes_voice(page: Page, group: Group, voice: EnrolledVoice) -> None:
    await page.ask(page_asks.DELETE_VOICE, page_asks.DeleteVoice(page.sign_in, group.id, voice.id))


@dataclass(frozen=True)
class Members:
    ann: Page
    enoch: Page


async def with_ann_and_bob(v: Voicewell) -> Members:
    ann, enoch = await v.signed_in("Ann"), await v.host("Enoch")
    invite = (await enoch.starts(FIRST)).guest_key
    await v.passes(minutes=2)
    assert await ann.joins(invite) == asks.BecameAMember(enoch.group)
    for voice in (ANN, BOB):
        await v.sessions[0].front_desk.keep_voice(voice)
    return Members(ann, enoch)


@on_an_evening
async def test_members_alone_see_and_delete_their_groups_voices(v: Voicewell) -> None:
    members = await with_ann_and_bob(v)
    ann, enoch = members.ann, members.enoch
    stranger, group = await v.host("Sam"), enoch.group
    both = [(group.id, "Ann", "nobodys"), (group.id, "Bob", "nobodys")]

    assert await voices_shown_to(ann) == await voices_shown_to(enoch) == both
    assert await voices_shown_to(stranger) == []
    for ask, asked in (
        (page_asks.DELETE_VOICE, page_asks.DeleteVoice(stranger.sign_in, group.id, ANN.id)),
        (asks.SAY_WHOSE_VOICE, asks.SayWhoseVoice(stranger.sign_in, group.id, ANN.id, mine=True)),
    ):
        assert await stranger.ask(ask, asked) == await stranger.account()
    assert await voices_shown_to(ann) == await voices_shown_to(enoch) == both

    for _ in range(2):
        await deletes_voice(ann, group, BOB)
    assert await voices_shown_to(ann) == await voices_shown_to(enoch) == both[:1]


@on_an_evening
async def test_voices_an_older_front_desk_saved_go_and_new_ones_can_be_saved(v: Voicewell) -> None:
    enoch = (await with_ann_and_bob(v)).enoch
    await v.closes()
    with closing(sqlite3.connect(v.outside.disk / "front_desk.sqlite3")) as saved, saved:
        saved.execute("DROP TABLE voices")
        saved.execute(
            "CREATE TABLE voices (group_id INTEGER NOT NULL REFERENCES groups ON DELETE CASCADE, id TEXT NOT NULL, "
            "version INTEGER NOT NULL, voice TEXT NOT NULL, PRIMARY KEY (group_id, id))"
        )
        saved.execute("INSERT INTO voices VALUES (?, ?, 1, ?)", (enoch.group.id, BOB.id, written(BOB)))
    await v.opens()
    assert await voices_shown_to(enoch) == []
    await v.sessions[0].front_desk.keep_voice(CHO)
    assert await voices_shown_to(enoch) == [(enoch.group.id, "Cho", "nobodys")]


@on_an_evening
async def test_a_voice_deleted_during_a_session_isnt_saved_by_it_again(v: Voicewell) -> None:
    enoch = (await with_ann_and_bob(v)).enoch
    session = v.sessions[0]
    session.line.answers_to_lose = 1
    assert await session.front_desk.keep_voice(CHO) is None

    for voice in (ANN, CHO):
        await deletes_voice(enoch, enoch.group, voice)

    assert await session.front_desk.keep_voice(ANN_LATER) == VoiceForgotten()
    assert await session.front_desk.keep_voice(CHO) == VoiceForgotten()
    assert await voices_shown_to(enoch) == [(enoch.group.id, "Bob", "nobodys")]


@on_an_evening
async def test_a_voice_someone_took_back_can_be_said_to_be_anothers(v: Voicewell) -> None:
    members = await with_ann_and_bob(v)
    ann, enoch = members.ann, members.enoch
    group = enoch.group

    for mine in (True, False):
        await says_whose_voice(ann, group, ANN, mine=mine)
    await says_whose_voice(enoch, group, ANN, mine=True)

    assert await voices_shown_to(enoch) == [(group.id, "Ann", "yours"), (group.id, "Bob", "nobodys")]


@on_an_evening
async def test_a_voice_stays_a_persons_own_as_a_session_hears_more_of_it_and_renames_it(v: Voicewell) -> None:
    members = await with_ann_and_bob(v)
    ann, enoch = members.ann, members.enoch
    await says_whose_voice(ann, enoch.group, ANN, mine=True)

    for changed in (ANN_LATER, replace(ANN_LATER, name="Annie")):
        assert await v.sessions[0].front_desk.keep_voice(changed) == changed

    assert await voices_shown_to(ann) == [(enoch.group.id, "Annie", "yours"), (enoch.group.id, "Bob", "nobodys")]


@on_an_evening
async def test_deleting_an_account_takes_its_own_voice_from_every_group_and_no_one_elses(v: Voicewell) -> None:
    members = await with_ann_and_bob(v)
    ann, enoch = members.ann, members.enoch
    sam = await v.host("Sam")
    invite = (await sam.starts(SECOND)).guest_key
    await v.passes(minutes=2)
    assert await ann.joins(invite) == asks.BecameAMember(sam.group)
    ours, theirs = v.sessions
    theirs.line.answers_to_lose = 1
    assert await theirs.front_desk.keep_voice(ANN) is None
    for untapped in (BOB, CHO):
        await theirs.front_desk.keep_voice(untapped)
    for group in (enoch.group, sam.group):
        await says_whose_voice(ann, group, ANN, mine=True)
    for mine in (True, False):
        await says_whose_voice(ann, sam.group, CHO, mine=mine)
    await says_whose_voice(enoch, enoch.group, BOB, mine=True)
    (herself,) = [member for member in members_in(await ann.account()) if member.you and member.group == enoch.group.id]
    await ann.removes(herself)

    assert await ann.deletes_the_account(None) == page_asks.SignedOut(page_asks.ByGoogle("voicewell-client"))

    for session in (ours, theirs):
        assert await session.front_desk.keep_voice(ANN_LATER) == VoiceForgotten()
    assert await voices_shown_to(enoch) == [(enoch.group.id, "Bob", "yours")]
    assert await voices_shown_to(sam) == [(sam.group.id, "Bob", "nobodys"), (sam.group.id, "Cho", "nobodys")]
