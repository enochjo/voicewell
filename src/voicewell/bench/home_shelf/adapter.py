"""The Home shelf port's adapter: the Bench's folder in the Home shelf's bucket on Tigris."""

from datetime import datetime
from typing import TYPE_CHECKING

import boto3

if TYPE_CHECKING:
    from mypy_boto3_s3.type_defs import ObjectTypeDef

# Tigris answers Amazon S3's asks here, as scripts/check-accounts reaches it.
TIGRIS = "https://fly.storage.tigris.dev"
# Every Bench file sits in this folder of the bucket, apart from the sessions' (GLOSSARY.md, Home shelf).
SHELF_FOLDER = "bench/"


class TigrisHomeShelf:
    """Keeps the HomeShelf's promises in `bucket` on Tigris, reached with the key `key_id` and its `secret`."""

    def __init__(self, bucket: str, key_id: str, secret: str) -> None:
        self._bucket = bucket
        self._credentials = (key_id, secret)
        self._s3 = boto3.client(
            "s3", endpoint_url=TIGRIS, region_name="auto", aws_access_key_id=key_id, aws_secret_access_key=secret
        )

    def __reduce__(self) -> tuple[type["TigrisHomeShelf"], tuple[str, str, str]]:
        # A copy handed to another process on this machine, as the Bench's clip players are, reaches the same bucket.
        return TigrisHomeShelf, (self._bucket, *self._credentials)

    def put(self, name: str, content: bytes) -> None:
        self._s3.put_object(Bucket=self._bucket, Key=SHELF_FOLDER + name, Body=content)

    def names(self, folder: str) -> list[str]:
        return [kept["Key"].removeprefix(SHELF_FOLDER) for kept in self._listed(SHELF_FOLDER + folder)]

    def get(self, name: str) -> bytes:
        kept: bytes = self._s3.get_object(Bucket=self._bucket, Key=SHELF_FOLDER + name)["Body"].read()
        return kept

    def kept_at(self, folder: str) -> dict[str, datetime]:
        return {
            kept["Key"].removeprefix(SHELF_FOLDER): kept["LastModified"] for kept in self._listed(SHELF_FOLDER + folder)
        }

    def delete(self, name: str) -> None:
        self._s3.delete_object(Bucket=self._bucket, Key=SHELF_FOLDER + name)

    def size_in_bytes(self) -> int:
        return sum(kept["Size"] for kept in self._listed(""))

    def _listed(self, prefix: str) -> list["ObjectTypeDef"]:
        """Every file in the bucket whose key starts with `prefix`."""
        pages = self._s3.get_paginator("list_objects_v2").paginate(Bucket=self._bucket, Prefix=prefix)
        return [kept for page in pages for kept in page.get("Contents", [])]
