"""Compare public input rasters with the images in a provider request."""

import hashlib
import io
from pathlib import Path


def image_receipt(data: bytes, mime: str, expected: list) -> dict:
    """Recognize exact bytes or a native re-encoding of the same oriented raster."""
    assets = [asset.read_bytes() if isinstance(asset, Path) else asset for asset in expected]
    exact = [i for i, raw in enumerate(assets) if raw == data]
    entry = {"mime": mime, "sha256": hashlib.sha256(data).hexdigest(),
             "size_bytes": len(data), "matches_input": exact, "exact_inputs": exact.copy()}
    try:
        from PIL import Image, ImageChops, ImageOps, ImageStat
    except ImportError:
        if len(exact) == len(assets):
            return entry
        raise RuntimeError("Install Pillow to verify re-encoded task images") from None

    def open_rgba(raw):
        with Image.open(io.BytesIO(raw)) as image:
            return ImageOps.exif_transpose(image).convert("RGBA")

    def thumbnail(image, background):
        # Compare both common treatments of transparent input. Downsampling
        # also tolerates the CLI/provider's native resampling and JPEG encoder.
        thumb = Image.new("RGB", image.size, background)
        thumb.paste(image, mask=image.getchannel("A"))
        return thumb.resize((96, 96), Image.Resampling.LANCZOS)

    with Image.open(io.BytesIO(data)) as image:
        entry["size"] = list(image.size)
    if len(exact) == len(assets):
        return entry
    actual = open_rgba(data)
    for index, raw in enumerate(assets):
        if index in exact:
            continue
        source = open_rgba(raw)
        # Allow one pixel of aspect-ratio rounding from native resizing.
        scale = min(actual.width / source.width, actual.height / source.height)
        if max(abs(source.width * scale - actual.width),
               abs(source.height * scale - actual.height)) > 1.5:
            continue
        # A PNG may be flattened onto white or black during native projection.
        for background in ("white", "black"):
            original = thumbnail(source, background)
            sent = thumbnail(actual, background)
            difference = ImageStat.Stat(ImageChops.difference(original, sent))
            contrast = max(ImageStat.Stat(original).stddev)
            if max(difference.rms) <= max(1.5, min(8, contrast * 0.12)):
                entry["matches_input"].append(index)
                break
    return entry
