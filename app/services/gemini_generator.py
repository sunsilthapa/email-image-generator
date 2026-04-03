"""
Image Generator Service
Generates product-swapped images using fal.ai Nano Banana Edit API.

Pipeline:
1. Claude builds N unique, detailed prompts (one per variation)
2. Both reference + product images are uploaded to fal.ai CDN
3. Each prompt is sent to Nano Banana edit with BOTH images in image_urls
4. The model SEES both images and generates the swap
5. Results are saved to disk
"""

import io
import os
import time
import requests
import fal_client
from pathlib import Path
from datetime import datetime
from PIL import Image

from app.config import FAL_KEY, FAL_MODEL, GENERATED_DIR, DATA_DIR

# Ensure fal_client picks up the key
os.environ.setdefault("FAL_KEY", FAL_KEY)


def _get_endpoint():
    """Build the fal.ai endpoint URL for the configured model."""
    return f"https://fal.run/fal-ai/{FAL_MODEL}/edit"


def _resolve_path(image_path: str) -> Path:
    """Resolve a DB image path to absolute path."""
    if image_path.startswith("/uploads/") or image_path.startswith("/generated/"):
        return DATA_DIR / image_path.lstrip("/")
    return Path(image_path)


def _resize_for_upload(image_path: Path, max_dim: int = 1024) -> bytes:
    """Load image, resize if needed, return JPEG bytes."""
    img = Image.open(image_path)
    w, h = img.size

    if max(w, h) > max_dim:
        if w > h:
            new_w = max_dim
            new_h = int(h * max_dim / w)
        else:
            new_h = max_dim
            new_w = int(w * max_dim / h)
        img = img.resize((new_w, new_h), Image.LANCZOS)

    if img.mode in ('RGBA', 'LA', 'P'):
        bg = Image.new('RGB', img.size, (255, 255, 255))
        if img.mode == 'P':
            img = img.convert('RGBA')
        bg.paste(img, mask=img.split()[-1] if img.mode in ('RGBA', 'LA') else None)
        img = bg
    elif img.mode != 'RGB':
        img = img.convert('RGB')

    buf = io.BytesIO()
    img.save(buf, format='JPEG', quality=90)
    buf.seek(0)
    return buf.read()


def _upload_to_fal(image_bytes: bytes, filename: str = "image.jpg") -> str:
    """Upload image bytes to fal.ai CDN storage using the official SDK."""
    if not FAL_KEY:
        raise ValueError("FAL_KEY is not set. Add it to your .env file.")

    url = fal_client.upload(image_bytes, "image/jpeg", file_name=filename)
    return url


def _generate_nano_banana(
    ref_url: str,
    product_url: str,
    prompt: str,
    num_images: int = 1,
    aspect_ratio: str = "4:5",
) -> list[bytes]:
    """
    Generate image(s) using fal.ai Nano Banana edit endpoint.
    Sends BOTH reference and product images so the model sees them.
    Returns list of generated image bytes.
    """
    if not FAL_KEY:
        raise ValueError("FAL_KEY is not set.")

    endpoint = _get_endpoint()
    headers = {
        "Authorization": f"Key {FAL_KEY}",
        "Content-Type": "application/json",
    }

    # Prepend reference-matching + natural usage instruction
    enhanced_prompt = (
        f"Recreate the first reference image exactly — same pose, same lighting, same background, "
        f"same camera angle, same color palette, same style — but swap in the product from the "
        f"second image. The person must look like they are GENUINELY USING the product naturally "
        f"(mid-action, natural grip, with natural product interaction and visible usage effects), "
        f"NOT just holding it up for display or showcasing the label to camera. "
        f"Keep everything else identical to the reference. {prompt}"
    )

    payload = {
        "prompt": enhanced_prompt,
        "image_urls": [ref_url, product_url],
        "num_images": num_images,
        "aspect_ratio": aspect_ratio,
        "resolution": "1K",
        "output_format": "png",
        "safety_tolerance": "4",
    }

    print(f"[fal] Calling {FAL_MODEL}/edit (num_images={num_images})...")
    print(f"[fal] Prompt: {enhanced_prompt[:150]}...")

    response = requests.post(endpoint, headers=headers, json=payload, timeout=180)
    response.raise_for_status()
    result = response.json()

    images = result.get("images", [])
    if not images:
        raise ValueError(f"Nano Banana returned no images: {result}")

    # Download all generated images
    downloaded = []
    for i, img_data in enumerate(images):
        image_url = img_data.get("url", "")
        if not image_url:
            print(f"[fal] Image {i+1} missing URL, skipping")
            continue

        img_response = requests.get(image_url, timeout=60)
        img_response.raise_for_status()
        downloaded.append(img_response.content)
        print(f"[fal] Downloaded image {i+1} ({len(img_response.content) / 1024:.1f} KB)")

    return downloaded


def generate_with_prompts(
    reference_image_path: str,
    product_image_path: str,
    variation_prompts: list[dict],
) -> list[dict]:
    """
    Generate images using pre-built Claude prompts via Nano Banana edit.

    Both the reference AND product images are sent to the model via image_urls,
    so the model actually SEES the product (unlike Flux which only got text).

    Args:
        reference_image_path: Path to reference image
        product_image_path: Path to product image
        variation_prompts: List of dicts from prompt_builder, each with:
            prompt, negative_prompt, creative_direction, settings

    Returns:
        List of dicts with: image_bytes, prompt_data (the full prompt dict)
    """
    ref_path = _resolve_path(reference_image_path)
    prod_path = _resolve_path(product_image_path)

    if not ref_path.exists():
        raise FileNotFoundError(f"Reference image not found: {ref_path}")
    if not prod_path.exists():
        raise FileNotFoundError(f"Product image not found: {prod_path}")

    if not FAL_KEY:
        raise ValueError("FAL_KEY is not set. Add it to your .env file.")

    # Upload BOTH images to fal storage
    print(f"[gen] Uploading reference image to fal storage...")
    ref_bytes = _resize_for_upload(ref_path)
    ref_url = _upload_to_fal(ref_bytes, f"ref_{ref_path.stem}.jpg")
    print(f"[gen] Reference uploaded: {ref_url[:80]}...")

    print(f"[gen] Uploading product image to fal storage...")
    prod_bytes = _resize_for_upload(prod_path)
    prod_url = _upload_to_fal(prod_bytes, f"prod_{prod_path.stem}.jpg")
    print(f"[gen] Product uploaded: {prod_url[:80]}...")

    results = []
    for i, prompt_data in enumerate(variation_prompts):
        variation_num = i + 1
        direction = prompt_data.get("creative_direction", f"Variation {variation_num}")
        prompt_text = prompt_data.get("prompt", "")
        aspect = prompt_data.get("settings", {}).get("aspect_ratio", "4:5")

        print(f"[gen] Variation {variation_num}/{len(variation_prompts)}: '{direction}'")

        try:
            img_list = _generate_nano_banana(
                ref_url=ref_url,
                product_url=prod_url,
                prompt=prompt_text,
                num_images=1,
                aspect_ratio=aspect,
            )

            if img_list:
                results.append({
                    "image_bytes": img_list[0],
                    "prompt_data": prompt_data,
                })
                print(f"[gen] Variation {variation_num} done ({len(img_list[0]) / 1024:.1f} KB)")

        except Exception as e:
            print(f"[gen] Variation {variation_num} failed: {e}")
            raise

        # Rate limiting delay between calls
        if i < len(variation_prompts) - 1:
            time.sleep(1.5)

    return results


def save_generated_image(
    image_bytes: bytes,
    client_id: int,
    generation_id: int,
    variation_number: int,
) -> str:
    """Save generated image to disk and return the relative URL path."""
    output_dir = GENERATED_DIR / str(client_id) / str(generation_id)
    output_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"var_{variation_number:02d}_{timestamp}.png"
    filepath = output_dir / filename

    filepath.write_bytes(image_bytes)

    print(f"[gen] Saved: {filepath} ({len(image_bytes) / 1024:.1f} KB)")
    return f"/generated/{client_id}/{generation_id}/{filename}"
