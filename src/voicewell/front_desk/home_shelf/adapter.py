from datetime import datetime
from typing import override

import boto3

TIGRIS = "https://fly.storage.tigris.dev"


class TigrisHomeShelf:
    def __init__(self, bucket: str, *, folder: str, key_id: str, secret: str) -> None:
        self._bucket = bucket
        self._folder = folder
        self._credentials = (key_id, secret)
        self._s3 = boto3.client(
            "s3", endpoint_url=TIGRIS, region_name="auto", aws_access_key_id=key_id, aws_secret_access_key=secret
        )

    @override
    def __reduce__(self) -> tuple[type["TigrisHomeShelf"], tuple[str, str, str, str]]:
        return TigrisHomeShelf, (self._bucket, self._folder, *self._credentials)

    def put(self, name: str, content: bytes) -> None:
        self._s3.put_object(Bucket=self._bucket, Key=self._folder + name, Body=content)

    def names(self, folder: str) -> list[str]:
        return list(self.kept_at(folder))

    def get(self, name: str) -> bytes:
        return self._s3.get_object(Bucket=self._bucket, Key=self._folder + name)["Body"].read()

    def kept_at(self, folder: str) -> dict[str, datetime]:
        pages = self._s3.get_paginator("list_objects_v2").paginate(Bucket=self._bucket, Prefix=self._folder + folder)
        listed = [kept for page in pages for kept in page.get("Contents", [])]
        return {kept["Key"].removeprefix(self._folder): kept["LastModified"] for kept in listed}

    def address(self, folder: str) -> str:
        return f"{TIGRIS}/{self._bucket}/{self._folder}{folder}"
