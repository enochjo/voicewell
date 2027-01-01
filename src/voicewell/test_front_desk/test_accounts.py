from pathlib import Path

from voicewell.front_desk.faked import members_in, money_in
from voicewell.front_desk.website import asks
from voicewell.hosting import page_asks
from voicewell.hosting.groups import GroupId
from voicewell.hosting.page_asks import Ready, SessionOver
from voicewell.shared.desk_link import (
    GuestKey,
    HostKey,
    VoiceForgotten,
)
from voicewell.shared.wire import written
from voicewell.test_front_desk.evening import ANN, BOB, FIRST, SECOND, Voicewell, at, on_an_evening, voices_kept


def saved_on(disk: Path) -> bytes:
    return b"".join(file.read_bytes() for file in disk.iterdir())


@on_an_evening
async def test_each_phone_signs_in_with_google_and_stays_so_until_that_phone_signs_out(v: Voicewell) -> None:
    phone, tablet = await v.signed_in("Enoch"), await v.signed_in("Enoch")
    made = await phone.makes("  독서 모임 ")
    await v.closes()
    await v.opens()
    signed_out = page_asks.SignedOut(page_asks.ByGoogle("voicewell-client"))

    assert await phone.ask(page_asks.SIGN_OUT, page_asks.SignOut(phone.sign_in)) == signed_out

    assert await phone.ask(page_asks.SEE_ACCOUNT, page_asks.SeeAccount(phone.sign_in)) == signed_out
    assert (
        await phone.ask(page_asks.START_SESSION, page_asks.StartSession(phone.sign_in, made.id, FIRST, None))
        == signed_out
    )
    assert await phone.refunds("$8.47") == signed_out
    assert await phone.deletes_the_account() == signed_out
    assert made.name == "독서 모임"
    assert (await tablet.account()).groups == (made,)
    assert v.runpod.gpus == []


@on_an_evening
async def test_a_phone_is_signed_out_after_90_days_unused_and_never_while_in_use(v: Voicewell) -> None:
    phone, tablet = await v.signed_in("Enoch"), await v.signed_in("Enoch")

    for _use in range(2):
        await v.closes()
        await v.passes(minutes=60 * 24 * 60)
        await v.opens()
        await phone.account()

    assert await tablet.ask(page_asks.SEE_ACCOUNT, page_asks.SeeAccount(tablet.sign_in)) == page_asks.SignedOut(
        page_asks.ByGoogle("voicewell-client")
    )
    await phone.account()


@on_an_evening
async def test_a_phone_in_use_all_day_has_the_database_copied_only_once(v: Voicewell) -> None:
    phone = await v.signed_in("Enoch")
    await v.passes(minutes=2)
    copied = v.shelf.kept_at("")

    for _hour in range(23):
        await v.passes(minutes=60)
        await phone.account()
    assert v.shelf.kept_at("") == copied

    await v.passes(minutes=60)
    await phone.account()
    await v.passes(minutes=2)
    assert v.shelf.kept_at("") != copied


@on_an_evening
async def test_a_sign_in_lasts_past_a_restart_but_cant_be_read_from_what_is_saved(v: Voicewell, tmp_path: Path) -> None:
    phone = await v.signed_in("Enoch")
    await v.passes(minutes=2)
    await v.closes()

    for saved in (saved_on(tmp_path), b"".join(v.shelf.files.values())):
        assert b"enoch@voicewell.test" in saved
        assert phone.sign_in.encode() not in saved

    await v.opens()
    await phone.account()


@on_an_evening
async def test_a_group_shows_to_its_members_alone_and_only_they_start_its_sessions(v: Voicewell) -> None:
    host, stranger = await v.host("Enoch"), await v.host("Sam")

    assert (await host.account()).groups == (host.group,)
    assert (await stranger.account()).groups == (stranger.group,)
    for group in (host.group.id, GroupId(99)):
        start = page_asks.StartSession(stranger.sign_in, group, FIRST, None)
        assert await stranger.ask(page_asks.START_SESSION, start) == page_asks.NotAMember()
    await v.passes(minutes=5)
    assert v.runpod.gpus == []


@on_an_evening
async def test_an_invite_lets_a_guest_in_and_into_the_group_and_gives_no_power_over_the_session(v: Voicewell) -> None:
    host = await v.host()
    key = (await host.starts(FIRST)).guest_key
    guest, late = await v.signed_in("Sam"), await v.signed_in("Ann")
    await v.until(1)
    assert isinstance(await guest.joins(key), asks.MembershipRefused)
    await v.until(2)

    await guest.ends(HostKey(key))
    assert await guest.receipt(HostKey(key)) is None
    assert isinstance(await guest.joins(GuestKey("made-up")), asks.MembershipRefused)
    assert isinstance(await guest.joins(GuestKey(FIRST)), asks.MembershipRefused)
    assert (await guest.account()).groups == ()
    assert await guest.joins(key) == await guest.joins(key) == asks.BecameAMember(host.group)
    assert (await guest.account()).groups == (await host.account()).groups == (host.group,)
    assert await guest.follows(GuestKey("made-up")) == SessionOver(was_live=False)

    await v.until(10)
    assert isinstance(await guest.follows(key), Ready)
    await host.ends(FIRST)
    for minutes in (10, 11, 40):
        await v.until(minutes)
        assert await late.follows(key) == await host.follows(FIRST) == SessionOver(was_live=True)
        assert isinstance(await late.joins(key), asks.MembershipRefused)
    assert (await late.account()).groups == ()
    assert await late.receipt(HostKey(key)) is None


@on_an_evening
async def test_members_see_one_anothers_names_and_any_of_them_may_leave_or_remove_another(v: Voicewell) -> None:
    host, guest, stranger = await v.host("Enoch"), await v.signed_in("Sam"), await v.host("Ann")
    key = (await host.starts(FIRST)).guest_key
    await v.until(2)
    await guest.joins(key)
    enoch, sam = members_in(await host.account())

    assert [(member.name, member.you) for member in (enoch, sam)] == [("Enoch", True), ("Sam", False)]
    assert [member.you for member in members_in(await guest.account())] == [False, True]
    for page in (host, guest, stranger):
        shown = await page.account()
        assert "@" not in written(shown)
        assert {member.group for member in members_in(shown)} == {group.id for group in shown.groups}

    assert await stranger.removes(sam) == await stranger.account()
    assert members_in(await host.account()) == (enoch, sam)

    for _ in range(2):
        assert (await host.removes(sam)).members == (enoch,)
        assert (await guest.account()).groups == ()
    start = page_asks.StartSession(guest.sign_in, host.group.id, SECOND, None)
    assert await guest.ask(page_asks.START_SESSION, start) == page_asks.NotAMember()
    assert (await guest.removes(enoch)).groups == ()
    assert members_in(await host.account()) == (enoch,)

    assert await guest.joins(key) == asks.BecameAMember(host.group)
    assert (await guest.removes(enoch)).groups == (host.group,)
    assert (await host.account()).groups == ()
    for _ in range(2):
        assert (await guest.removes(sam, group_may_go=True)).groups == ()


@on_an_evening
async def test_a_group_its_last_member_leaves_goes_with_its_voices_and_the_session_they_host_goes_on(
    v: Voicewell,
) -> None:
    host = await v.host()
    family = await host.makes("Family")
    key = (await host.starts(FIRST)).guest_key
    await v.until(2)
    await v.sessions[0].front_desk.keep_voice(BOB)
    assert voices_kept(v) == {1: ["Bob"], 2: []}
    (alone, _) = members_in(await host.account())

    assert alone in members_in(await host.removes(alone))
    assert voices_kept(v) == {1: ["Bob"], 2: []}

    assert (await host.removes(alone, group_may_go=True)).groups == (family,)

    assert voices_kept(v) == {2: []}
    assert await v.sessions[0].front_desk.keep_voice(ANN) == VoiceForgotten()
    assert isinstance(await (await v.signed_in("Sam")).joins(key), asks.MembershipRefused)
    await v.until(10)
    assert isinstance(await host.follows(FIRST), Ready)
    await host.ends(FIRST)
    await v.until(11)
    receipt = await host.receipt(FIRST)
    assert receipt is not None
    assert (receipt["group"], receipt["ended_at"]) == ("Book club", at(10))
    assert [each.total for each in money_in(await host.account()).receipts] == [receipt["total"]]
    assert v.runpod.still_rented == []
