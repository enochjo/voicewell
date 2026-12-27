from datetime import timedelta

import boto3

TIGRIS = "https://fly.storage.tigris.dev"


class TigrisHomeShelf:
    def __init__(self, bucket: str, *, folder: str, key_id: str, secret: str) -> None:
        self._bucket = bucket
        self._folder = folder
        self._s3 = boto3.client(
            "s3", endpoint_url=TIGRIS, region_name="auto", aws_access_key_id=key_id, aws_secret_access_key=secret
        )

    def put(self, name: str, content: bytes) -> None:
        self._s3.put_object(Bucket=self._bucket, Key=self._folder + name, Body=content)

    def names(self, folder: str) -> list[str]:
        pages = self._s3.get_paginator("list_objects_v2").paginate(Bucket=self._bucket, Prefix=self._folder + folder)
        return [kept["Key"].removeprefix(self._folder) for page in pages for kept in page.get("Contents", [])]

    def get(self, name: str) -> bytes:
        return self._s3.get_object(Bucket=self._bucket, Key=self._folder + name)["Body"].read()

    def link_to_read(self, name: str, lasts: timedelta) -> str:
        return self._s3.generate_presigned_url(
            "get_object", {"Bucket": self._bucket, "Key": self._folder + name}, int(lasts.total_seconds())
        )

    def link_to_write(self, name: str, lasts: timedelta) -> str:
        return self._s3.generate_presigned_url(
            "put_object", {"Bucket": self._bucket, "Key": self._folder + name}, int(lasts.total_seconds())
        )
