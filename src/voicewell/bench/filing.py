"""The one-time filing of what the Mac and the Home shelf kept before the Bench took languages as data: English's
Recorded hearings filed as English, keeping their fingerprints so none is heard again, and AMI filed as a collection.
Safe to run again: what is filed already is left as it is."""

from voicewell.bench.hearing.recorded_hearings import filed_by_language as hearings_filed_by_language
from voicewell.bench.mac import Mac
from voicewell.bench.translation.transcripts import ami_filed_by_collection


def filed_by_language(mac: Mac) -> str:
    """Files what `mac` and its Home shelf kept before languages were data, renting nothing; what it did, in a line."""
    on_shelf, on_mac = hearings_filed_by_language(mac.shelf, mac.recorded_hearings)
    ami = ami_filed_by_collection(mac.bench_folder)
    if not (on_shelf or on_mac or ami):
        return "Every Recorded hearing was already filed by language; nothing changed."
    said = (
        f"Filed {on_shelf} Recorded hearing{'s' * (on_shelf != 1)} as English on the Home shelf, and {on_mac} "
        f"cop{'ies' if on_mac != 1 else 'y'} of them on the Mac, so they replay as before; no GPU was rented."
    )
    return f"{said} AMI's transcripts moved into sources/ami." if ami else said
