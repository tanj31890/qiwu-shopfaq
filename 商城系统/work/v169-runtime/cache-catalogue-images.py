"""Package product covers from the official photos recorded in the catalogue."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import io
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import urlopen

from PIL import Image, ImageOps


HERE = Path(__file__).resolve().parent
SOURCE_HOST = "cdn.shopify.com"
ID = re.compile(r"RETAIL-[a-z0-9-]+-[0-9]+")


def image_variants(url, width):
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.netloc != SOURCE_HOST:
        return
    parameters = [(key, value) for key, value in parse_qsl(parts.query) if key != "width"]
    yield urlunsplit(parts._replace(query=urlencode(parameters + [("width", width)])))
    yield url


def encode_image(data, width):
    with Image.open(io.BytesIO(data)) as picture:
        picture = ImageOps.exif_transpose(picture)
        has_alpha = "A" in picture.getbands() or "transparency" in picture.info
        picture = picture.convert("RGBA" if has_alpha else "RGB")
        picture.thumbnail((width, width), Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        picture.save(buffer, "WEBP", quality=81, method=4)
        return buffer.getvalue()


def download(url, width):
    for requested in image_variants(url, width):
        try:
            with urlopen(requested, timeout=12) as response:
                return encode_image(response.read(16 * 1024 * 1024), width)
        except (OSError, ValueError):
            continue
    raise ValueError(f"No accessible product picture at {url}")


def record_image(item, output, existing):
    key = item["id"]
    if not ID.fullmatch(key):
        raise ValueError(f"Unexpected catalogue ID {key}")
    candidates = [url for url in dict.fromkeys([item["image"], *item.get("images", [])]) if url]
    path = output / f"{key}.webp"
    if existing in candidates and path.is_file():
        with Image.open(path) as picture:
            picture.verify()
        return existing
    for candidate in candidates:
        try:
            data = download(candidate, 520)
        except ValueError:
            continue
        path.write_bytes(data)
        return candidate
    raise ValueError("No accessible product-specific picture")


def cache_details(products, workers):
    output = HERE / "catalogue-details"
    output.mkdir(exist_ok=True)
    brands = {"Duckworth", "Nisolo", "ALPAKA"}
    sources = {url for item in products if item["brand"] in brands
               for url in [item["image"], *item.get("images", []), *(v["image"] for v in item["variants"])] if url}
    sources.update(v["image"] for item in products if item["id"] == "RETAIL-umbra-7206379749512"
                   for v in item["variants"] if v.get("image"))
    files = {url: sha256(url.encode("utf8")).hexdigest() + ".webp" for url in sources}
    pending = {url: output / name for url, name in files.items() if not (output / name).is_file()}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        tasks = {pool.submit(download, url, 1080): url for url in pending}
        for task in as_completed(tasks):
            pending[tasks[task]].write_bytes(task.result())
    ledger = output / "sources.json"
    ledger.write_text(json.dumps(dict(sorted(files.items())), indent=2) + "\n", encoding="utf8")
    print(f"{len(files)} larger detail images stored")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=16)
    parser.add_argument("--wear-details", action="store_true")
    args = parser.parse_args()
    output = HERE / "catalogue-images"
    output.mkdir(exist_ok=True)
    ledger = output / "sources.json"
    verified = json.loads(ledger.read_bytes()) if ledger.is_file() else {}
    products = json.loads((HERE / "retail-products.json").read_bytes())
    errors = []
    with ThreadPoolExecutor(max_workers=args.workers) as workers:
        tasks = {workers.submit(record_image, item, output, verified.get(item["id"])): item for item in products}
        for number, task in enumerate(as_completed(tasks), 1):
            item = tasks[task]
            key = item["id"]
            try:
                verified[key] = task.result()
            except (OSError, ValueError) as error:
                errors.append(key)
                print(f"{key} {item['url']} {error}", file=sys.stderr)
            if number % 200 == 0:
                print(f"Checked {number}/{len(tasks)} covers", flush=True)
    ledger.write_text(json.dumps(dict(sorted(verified.items())), ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(f"{len(products) - len(errors)}/{len(products)} catalogue covers available")
    if errors:
        sys.exit(1)
    if args.wear_details:
        cache_details(products, args.workers)


if __name__ == "__main__":
    main()
