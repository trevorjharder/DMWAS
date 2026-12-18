"""Private photo storage. Browser-facing routes never expose a bucket key or URL."""

from functools import lru_cache
import os
from pathlib import Path
import subprocess
import sys

from flask import abort, current_app
from botocore.exceptions import BotoCoreError, ClientError


MAX_DERIVATIVE = 6 * 1024**2


def normalized(upload):
    limit = current_app.config["BACKCOUNTRY_PHOTO_BYTES"]
    data = upload.read(limit + 1)
    if len(data) > limit:
        abort(413)
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(Path(__file__).with_name("photo_worker.py"))],
            input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            env={key: os.environ[key] for key in ("PATH", "SYSTEMROOT", "TEMP", "TMP") if key in os.environ},
        )
    except subprocess.TimeoutExpired:
        raise ValueError("Photo processing timed out. Try a smaller photograph.") from None
    if result.returncode or not 0 < len(result.stdout) <= MAX_DERIVATIVE:
        raise ValueError("Choose a still JPEG, PNG or WebP up to 40 megapixels.")
    return result.stdout


def setting(key):
    return os.environ.get("BACKCOUNTRY_PHOTO_" + key, "").strip()


def configured():
    return bool(current_app.config.get("BACKCOUNTRY_PHOTO_LOCAL_DIR") or (
        setting("ENDPOINT").startswith("https://") and setting("BUCKET") and
        setting("ACCESS_KEY") and setting("SECRET_KEY")
    ))


@lru_cache(maxsize=1)
def client():
    import boto3
    from botocore.config import Config

    return boto3.client("s3", endpoint_url=setting("ENDPOINT"), region_name=setting("REGION") or "auto",
                        aws_access_key_id=setting("ACCESS_KEY"), aws_secret_access_key=setting("SECRET_KEY"),
                        config=Config(signature_version="s3v4", connect_timeout=4, read_timeout=10,
                                      retries={"total_max_attempts": 2}))


def storage(action, key, data=None, *, gps=False):
    unavailable = "Private GPS storage is unavailable." if gps else "Private photo storage is unavailable."
    if not configured():
        abort(503, description=unavailable)
    local = current_app.config.get("BACKCOUNTRY_PHOTO_LOCAL_DIR")
    try:
        if local:
            path = Path(local) / ("gps" if gps else "") / key
            if action == "save":
                path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                path.write_bytes(data)
            elif action == "delete":
                path.unlink(missing_ok=True)
            else:
                return path.read_bytes()
        else:
            args = {"Bucket": setting("BUCKET"), "Key": ("gps/" if gps else "reports/") + key}
            if action == "save":
                client().put_object(**args, Body=data, ContentType="application/json" if gps else "image/jpeg",
                                    CacheControl="private, no-store")
            elif action == "delete":
                client().delete_object(**args)
            else:
                stream = client().get_object(**args)["Body"]
                try:
                    return stream.read((20 * 1024**2 if gps else MAX_DERIVATIVE) + 1)
                finally:
                    stream.close()
    except (OSError, BotoCoreError, ClientError):
        abort(503, description=unavailable)
