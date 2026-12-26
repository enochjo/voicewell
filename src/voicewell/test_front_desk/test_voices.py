from dataclasses import replace

from voicewell.front_desk.groups import Group
from voicewell.front_desk.website import asks
from voicewell.shared.desk_link import EnrolledVoice, VoiceForgotten, VoiceId
from voicewell.test_front_desk.evening import ANN, BOB, FIRST, SECOND, Page, Voicewell, on_an_evening

ANN_LATER = replace(ANN, voiceprint=(0.75, 0.5))


async def says_whose_voice(page: Page, group: Group, voice: EnrolledVoice, *, mine: bool) -> None:
    await page.ask(asks.SAY_WHOSE_VOICE, asks.SayWhoseVoice(page.sign_in, group.id, voice.id, mine))


async def deletes_voice(page: Page, group: Group, voice: EnrolledVoice) -> None:
    await page.ask(asks.DELETE_VOICE, asks.DeleteVoice(page.sign_in, group.id, voice.id))


async def with_ann_and_bob(v: Voicewell) -> tuple[Page, Page]:
    ann, enoch = await v.signed_in("Ann"), await v.host("Enoch")
    invite = (await enoch.starts(FIRST)).guest_key
    await v.passes(minutes=2)
    assert await ann.joins(invite) == asks.BecameAMember(enoch.group)
    for voice in (ANN, BOB):
        await v.sessions[0].front_desk.keep_voice(voice)
    return ann, enoch


@on_an_evening
async def test_members_alone_see_and_delete_their_groups_voices(v: Voicewell) -> None:
    ann, enoch = await with_ann_and_bob(v)
    stranger, group = await v.host("Sam"), enoch.group
    both = [(group.id, "Ann", "nobodys"), (group.id, "Bob", "nobodys")]

    assert await ann.voices() == await enoch.voices() == both
    assert await stranger.voices() == []
    for ask, asked in (
        (asks.DELETE_VOICE, asks.DeleteVoice(stranger.sign_in, group.id, ANN.id)),
        (asks.SAY_WHOSE_VOICE, asks.SayWhoseVoice(stranger.sign_in, group.id, ANN.id, mine=True)),
    ):
        assert await stranger.ask(ask, asked) == await stranger.account()
    assert await ann.voices() == await enoch.voices() == both

    for _ in range(2):
        await deletes_voice(ann, group, BOB)
    assert await ann.voices() == await enoch.voices() == both[:1]


@on_an_evening
async def test_a_voice_deleted_during_a_session_isnt_saved_by_it_again(v: Voicewell) -> None:
    _ann, enoch = await with_ann_and_bob(v)
    session, cho = v.sessions[0], replace(BOB, id=VoiceId("cho"), name="Cho")
    session.line.answers_to_lose = 1
    assert await session.front_desk.keep_voice(cho) is None

    for voice in (ANN, cho):
        await deletes_voice(enoch, enoch.group, voice)

    assert await session.front_desk.keep_voice(ANN_LATER) == VoiceForgotten()
    assert await session.front_desk.keep_voice(cho) == VoiceForgotten()
    assert await enoch.voices() == [(enoch.group.id, "Bob", "nobodys")]


@on_an_evening
async def test_a_voice_is_whoevers_said_so_first_until_they_take_it_back(v: Voicewell) -> None:
    ann, enoch = await with_ann_and_bob(v)
    group = enoch.group

    await says_whose_voice(ann, group, ANN, mine=True)
    for mine in (True, False):
        await says_whose_voice(enoch, group, ANN, mine=mine)

    assert await ann.voices() == [(group.id, "Ann", "yours"), (group.id, "Bob", "nobodys")]
    assert await enoch.voices() == [(group.id, "Ann", "someones"), (group.id, "Bob", "nobodys")]

    await says_whose_voice(ann, group, ANN, mine=False)
    await says_whose_voice(enoch, group, ANN, mine=True)
    assert await enoch.voices() == [(group.id, "Ann", "yours"), (group.id, "Bob", "nobodys")]


@on_an_evening
async def test_a_voice_stays_a_persons_own_as_a_session_hears_more_of_it_and_renames_it(v: Voicewell) -> None:
    ann, enoch = await with_ann_and_bob(v)
    await says_whose_voice(ann, enoch.group, ANN, mine=True)

    for changed in (ANN_LATER, replace(ANN_LATER, name="Annie")):
        assert await v.sessions[0].front_desk.keep_voice(changed) == changed

    assert await ann.voices() == [(enoch.group.id, "Annie", "yours"), (enoch.group.id, "Bob", "nobodys")]


@on_an_evening
async def test_deleting_an_account_takes_its_own_voice_from_every_group_and_no_one_elses(v: Voicewell) -> None:
    ann, enoch = await with_ann_and_bob(v)
    sam = await v.host("Sam")
    invite = (await sam.starts(SECOND)).guest_key
    await v.passes(minutes=2)
    assert await ann.joins(invite) == asks.BecameAMember(sam.group)
    ours, theirs = v.sessions
    theirs.line.answers_to_lose = 1
    assert await theirs.front_desk.keep_voice(ANN) is None
    for group in (enoch.group, sam.group):
        await says_whose_voice(ann, group, ANN, mine=True)
    await says_whose_voice(enoch, enoch.group, BOB, mine=True)
    (herself,) = [member for member in (await ann.account()).members if member.you and member.group == enoch.group.id]
    await ann.removes(herself)

    assert await ann.deletes_the_account() == asks.SignedOut("voicewell-client")

    for session in (ours, theirs):
        assert await session.front_desk.keep_voice(ANN_LATER) == VoiceForgotten()
    assert await enoch.voices() == [(enoch.group.id, "Bob", "yours")]
    assert await sam.voices() == []
