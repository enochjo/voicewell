"""Adds a model to the Model mirror: fetches each named file of a Hugging Face model at one revision, the only time
Hugging Face is read, keeps it in the mirror under its content's SHA-256, and prints the files' pin. Run by hand as
scripts/mirror-model, after checking the model's licence lets it be redistributed."""

import argparse
import hashlib
import os
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

import boto3
from boto3.s3.transfer import TransferConfig
from botocore.exceptions import ClientError
from huggingface_hub import hf_hub_download

from voicewell.home_shelf.adapter import TIGRIS
from voicewell.model_mirror import BUCKET

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

# Parts sent at once, each this many bytes, so a model of tens of GB goes up in minutes; unmeasured.
_SENT = TransferConfig(multipart_chunksize=64 << 20, max_concurrency=16)
_CHUNK = 1 << 20


def main() -> None:
    asked = argparse.ArgumentParser(description=__doc__)
    asked.add_argument("model", help='the model on Hugging Face, as "cis-lmu/glotlid"')
    asked.add_argument("revision", help="the commit to fetch it at")
    asked.add_argument("files", nargs="+", help="each file of it to mirror")
    asked.add_argument(
        "--licence", type=Path, help="a file holding its licence's text, kept beside it as LICENSE, when it has none"
    )
    given = asked.parse_args()
    mirror = boto3.client(
        "s3",
        endpoint_url=TIGRIS,
        region_name="auto",
        aws_access_key_id=os.environ["TIGRIS_HOME_KEY_ID"],
        aws_secret_access_key=os.environ["TIGRIS_HOME_SECRET"],
    )
    pin: dict[str, str] = {}
    for name in given.files:
        with tempfile.TemporaryDirectory() as fetched:
            pin[name] = _kept(
                mirror, Path(hf_hub_download(given.model, name, revision=given.revision, local_dir=fetched))
            )
            print(f"  {name}: {pin[name]}", flush=True)
    if given.licence:
        pin["LICENSE"] = _kept(mirror, given.licence)
    print(f'fetched_from="{given.model} at {given.revision}"')
    print("files=" + repr(pin))


def _sha256(path: Path) -> str:
    read = hashlib.sha256()
    with path.open("rb") as file:
        while chunk := file.read(_CHUNK):
            read.update(chunk)
    return read.hexdigest()


def _kept(mirror: "S3Client", path: Path) -> str:
    """The SHA-256 of the file at `path`, which the mirror then holds under it."""
    content_hash = _sha256(path)
    try:
        mirror.head_object(Bucket=BUCKET, Key=content_hash)
    except ClientError as error:
        if error.response.get("ResponseMetadata", {}).get("HTTPStatusCode") != 404:
            raise
        mirror.upload_file(str(path), BUCKET, content_hash, Config=_SENT)
    return content_hash


if __name__ == "__main__":
    main()
