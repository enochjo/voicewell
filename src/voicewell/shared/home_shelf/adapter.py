from collections.abc import Generator
from contextlib import contextmanager
from datetime import timedelta

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from voicewell.shared.home_shelf import HomeShelfFailed
from voicewell.shared.keys import Key

_TIGRIS = "https://fly.storage.tigris.dev"


@contextmanager
def _asked() -> Generator[None, None, None]:
    try:
        yield
    except (BotoCoreError, ClientError) as failed:
        raise HomeShelfFailed(f"The Home shelf gave no answer: {failed}") from failed


class TigrisHomeShelf:
    def __init__(self, bucket: str, *, key_id: str, secret: Key) -> None:
        self._bucket = bucket
        self._s3 = boto3.client(
            "s3",
            endpoint_url=_TIGRIS,
            region_name="auto",
            aws_access_key_id=key_id,
            aws_secret_access_key=secret.in_the_clear,
        )

    def put(self, name: str, content: bytes) -> None:
        with _asked():
            self._s3.put_object(Bucket=self._bucket, Key=name, Body=content)

    def names(self, folder: str) -> list[str]:
        with _asked():
            pages = self._s3.get_paginator("list_objects_v2").paginate(Bucket=self._bucket, Prefix=folder)
            return [kept["Key"] for page in pages for kept in page.get("Contents", [])]

    def get(self, name: str) -> bytes:
        with _asked():
            return self._s3.get_object(Bucket=self._bucket, Key=name)["Body"].read()

    def link_to_read(self, name: str, lasts: timedelta) -> str:
        return self._s3.generate_presigned_url(
            "get_object", {"Bucket": self._bucket, "Key": name}, int(lasts.total_seconds())
        )

    def link_to_write(self, name: str, lasts: timedelta) -> str:
        return self._s3.generate_presigned_url(
            "put_object", {"Bucket": self._bucket, "Key": name}, int(lasts.total_seconds())
        )
