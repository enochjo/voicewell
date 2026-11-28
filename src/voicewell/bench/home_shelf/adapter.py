"""The Home shelf port's adapter: the Bench's folder in the Home shelf's bucket on Tigris."""

import boto3

# Tigris answers Amazon S3's asks here, as scripts/check-accounts reaches it.
TIGRIS = "https://fly.storage.tigris.dev"
# Every Bench file sits in this folder of the bucket, apart from the sessions' (GLOSSARY.md, Home shelf).
SHELF_FOLDER = "bench/"


class TigrisHomeShelf:
    """Keeps the HomeShelf's promises in `bucket` on Tigris, reached with the key `key_id` and its `secret`."""

    def __init__(self, bucket: str, key_id: str, secret: str) -> None:
        self._bucket = bucket
        self._s3 = boto3.client(
            "s3", endpoint_url=TIGRIS, region_name="auto", aws_access_key_id=key_id, aws_secret_access_key=secret
        )

    def put(self, name: str, content: bytes) -> None:
        self._s3.put_object(Bucket=self._bucket, Key=SHELF_FOLDER + name, Body=content)

    def get(self, name: str) -> bytes:
        kept: bytes = self._s3.get_object(Bucket=self._bucket, Key=SHELF_FOLDER + name)["Body"].read()
        return kept
