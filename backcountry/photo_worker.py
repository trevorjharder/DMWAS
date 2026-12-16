"""Decode one bounded upload in a short-lived process. Only a clean JPEG leaves it."""

from io import BytesIO
import sys
import warnings

from PIL import Image, ImageOps


def normalize(source):
    Image.MAX_IMAGE_PIXELS = 40_000_000
    warnings.simplefilter("error", Image.DecompressionBombWarning)
    with Image.open(source, formats=("JPEG", "PNG", "WEBP")) as image:
        if getattr(image, "is_animated", False) or max(image.size) > 16000:
            raise ValueError("Unsupported dimensions or animation.")
        image.draft("RGB", (2400, 2400))
        image.thumbnail((2400, 2400))
        oriented = ImageOps.exif_transpose(image)
        clean = Image.new("RGB", oriented.size, "white")
        if "A" in oriented.getbands():
            clean.paste(oriented, mask=oriented.getchannel("A"))
        else:
            clean.paste(oriented.convert("RGB"))
        output = BytesIO()
        clean.save(output, "JPEG", quality=85)
        return output.getvalue()


if __name__ == "__main__":
    if sys.platform.startswith("linux"):
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (512 * 1024**2, 512 * 1024**2))
        resource.setrlimit(resource.RLIMIT_CPU, (15, 16))
    try:
        sys.stdout.buffer.write(normalize(BytesIO(sys.stdin.buffer.read())))
    except Exception:
        sys.exit(1)
