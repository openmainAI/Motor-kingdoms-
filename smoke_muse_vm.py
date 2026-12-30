#!/usr/bin/env python3
"""Live VM preflight for APIs, image downloads and real rembg/ONNX."""
from __future__ import annotations

import json
import sys
from io import BytesIO
from PIL import Image, ImageDraw

import preparador


def main() -> int:
    report = {"apis": [], "rembg": {}, "ok": False}
    providers = [
        (preparador.MetProvider(), "armor"),
        (preparador.ClevelandProvider(), "armor"),
        (preparador.CommonsProvider(), "medieval shield"),
    ]
    for provider, query in providers:
        entry = {"provider": provider.name, "query": query}
        try:
            results = provider.search(query, 1)
            entry["candidates"] = len(results)
            if results:
                candidate = results[0]
                payload, response_mime = preparador.download_image(candidate.image_url)
                image_format, width, height, mime = preparador._image_info(payload)
                entry.update({"download": "OK", "candidate_id": candidate.candidate_id,
                              "license": candidate.license_name, "response_mime": response_mime,
                              "image_format": image_format, "dimensions": [width, height],
                              "bytes": len(payload)})
            else:
                entry["download"] = "NO_HIT"
        except Exception as error:
            entry["error"] = str(error)
        report["apis"].append(entry)

    image = Image.new("RGB", (900, 900), "white")
    draw = ImageDraw.Draw(image)
    draw.ellipse((250, 100, 650, 820), fill=(100, 35, 25))
    draw.rectangle((390, 420, 510, 820), fill=(60, 40, 30))
    source = BytesIO()
    image.save(source, format="PNG")
    try:
        cutout = preparador._rembg_segment(source.getvalue())
        width, height, alpha_ratio = preparador._validate_rgba_cutout(cutout)
        report["rembg"] = {"status": "OK", "dimensions": [width, height],
                           "transparent_pixel_ratio": round(alpha_ratio, 5),
                           "cutout_bytes": len(cutout)}
    except Exception as error:
        report["rembg"] = {"status": "FAILED", "error": str(error)}

    api_successes = sum(1 for item in report["apis"] if item.get("download") == "OK")
    api_errors = sum(1 for item in report["apis"] if "error" in item)
    report["api_download_successes"] = api_successes
    report["api_errors"] = api_errors
    report["ok"] = api_successes >= 1 and report["rembg"].get("status") == "OK"
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
