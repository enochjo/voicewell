"""The Home shelf port's adapter: one folder of the Home shelf's bucket on Tigris."""

import functools
from datetime import datetime
from typing import TYPE_CHECKING

import boto3
from botocore.exceptions import ClientError

from voicewell.home_shelf import Kept

if TYPE_CHECKING:
    from mypy_boto3_s3.type_defs import ObjectTypeDef

# Tigris answers Amazon S3's asks here, as scripts/check-accounts reaches it.
TIGRIS = "https://fly.storage.tigris.dev"
# The bucket's folders (GLOSSARY.md, Home shelf): the Benchmark's files, and every Group's Enrolled voices, the only
# folder the Session key reaches.
BENCHMARK_FOLDER = "benchmark/"
VOICES_FOLDER = "voices/"
# How Tigris refuses a change made only if a file is unchanged since read, or only if it is new: 412, checked on the
# bucket (ADR 174); and 404 when the file is gone, as Amazon S3 answers.
_REFUSED = (412, 404)


class TigrisHomeShelf:
    """Keeps the HomeShelf's promises in the folder `folder`, a path of folders ending in `/`, of `bucket` on Tigris,
    reached with the key `key_id` and its `secret`."""

    def __init__(self, bucket: str, folder: str, key_id: str, secret: str) -> None:
        self._bucket = bucket
        self._folder = folder
        self._credentials = (key_id, secret)
        self._s3 = boto3.client(
            "s3", endpoint_url=TIGRIS, region_name="auto", aws_access_key_id=key_id, aws_secret_access_key=secret
        )

    def __reduce__(self) -> tuple[type["TigrisHomeShelf"], tuple[str, str, str, str]]:
        # A copy handed to another process on this machine, as the Benchmark's clip players are, reaches the same bucket.
        return TigrisHomeShelf, (self._bucket, self._folder, *self._credentials)

    def put(self, name: str, content: bytes) -> None:
        self._s3.put_object(Bucket=self._bucket, Key=self._folder + name, Body=content)

    def copy(self, name: str, to: str) -> None:
        # Tigris copies it in place, so nothing passes through this machine.
        self._s3.copy_object(
            Bucket=self._bucket, Key=self._folder + to, CopySource={"Bucket": self._bucket, "Key": self._folder + name}
        )

    def create(self, name: str, content: bytes) -> str | None:
        return self._put_only_if(name, content, None)

    def replace(self, name: str, content: bytes, version: str) -> str | None:
        return self._put_only_if(name, content, version)

    def delete(self, name: str, version: str) -> None:
        try:
            self._s3.delete_object(Bucket=self._bucket, Key=self._folder + name, IfMatch=version)
        except ClientError as error:
            if not _refused(error):
                raise

    def names(self, folder: str) -> list[str]:
        return [kept["Key"].removeprefix(self._folder) for kept in self._listed(self._folder + folder)]

    def get(self, name: str) -> Kept:
        kept = self._s3.get_object(Bucket=self._bucket, Key=self._folder + name)
        return Kept(kept["Body"].read(), kept["ETag"])

    def kept_at(self, folder: str) -> dict[str, datetime]:
        return {
            kept["Key"].removeprefix(self._folder): kept["LastModified"] for kept in self._listed(self._folder + folder)
        }

    def address(self, folder: str) -> str:
        return f"{TIGRIS}/{self._bucket}/{self._folder}{folder}"

    def size_in_bytes(self) -> int:
        return sum(kept["Size"] for kept in self._listed(""))

    def _put_only_if(self, name: str, content: bytes, version: str | None) -> str | None:
        """Keeps `content` under `name` only if the keep `version` is still there, or for None, if nothing is there:
        the new keep's version, or None if refused."""
        put = functools.partial(self._s3.put_object, Bucket=self._bucket, Key=self._folder + name, Body=content)
        try:
            kept = put(IfNoneMatch="*") if version is None else put(IfMatch=version)
        except ClientError as error:
            if _refused(error):
                return None
            raise
        return kept["ETag"]

    def _listed(self, prefix: str) -> list["ObjectTypeDef"]:
        """Every file in the bucket whose key starts with `prefix`."""
        pages = self._s3.get_paginator("list_objects_v2").paginate(Bucket=self._bucket, Prefix=prefix)
        return [kept for page in pages for kept in page.get("Contents", [])]


def _refused(error: ClientError) -> bool:
    """Whether `error` is Tigris refusing a change made only if a file is new, or unchanged since read."""
    return error.response.get("ResponseMetadata", {}).get("HTTPStatusCode") in _REFUSED
