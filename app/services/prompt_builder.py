"""
Prompt Builder Service
Uses Claude to transform a simple user prompt into multiple detailed,
professional image generation prompts — each with unique creative direction.

The Nano Banana edit model receives BOTH images (reference + product) visually,
so prompts focus on scene composition and creative direction rather than
describing what the product looks like.
"""

import json
import base64
import io
from pathlib import Path
from PIL import Image
from anthropic import Anthropic

from app.config import ANTHROPIC_API_KEY, DATA_DIR

SYSTEM_PROMPT = """You are a world-class product photography director with 20 years of experience
creating images for DTC e-commerce brands. You specialize in product-swap image editing
where a product is seamlessly integrated into an existing scene.

You will receive:
1. A REFERENCE IMAGE — the scene/pose/setting/lighting/background to EXACTLY MATCH
2. A PRODUCT IMAGE — the actual product to place in the scene
3. A USER PROMPT — the basic instruction (pay close attention to this)
4. BRAND CONTEXT — the brand name and description (use this to understand the product
   category and determine the appropriate usage action)

YOUR #1 PRIORITY: The generated image must look as close to the REFERENCE IMAGE as possible.
The ONLY change should be swapping in the new product. Everything else must stay the same.

IMPORTANT: The AI image model will SEE both images directly. You do NOT need to describe
what the product looks like — the model will see it.

═══════════════════════════════════════════════════════════════
CRITICAL — NATURAL USAGE vs PRODUCT DISPLAY
═══════════════════════════════════════════════════════════════

Look carefully at the reference image and describe HOW the person is INTERACTING with the
product. The person should look like they are GENUINELY USING the product mid-action,
NOT posing with it like a product showcase.

USE THE BRAND DESCRIPTION to understand the product type and determine the appropriate
usage action. Different products have different natural usage patterns:

  - Body care (soap, body wash): lathering, scrubbing, rubbing across skin, visible suds/foam
  - Hair care (shampoo, oil, serum): massaging into scalp, running through hair strands,
    dispensing onto palm, visible product in hair
  - Skin care (cream, moisturizer, serum): smoothing onto face/arms, dabbing with fingertips,
    pressing into skin, visible cream/product on skin
  - Fragrance (perfume, cologne): spraying onto wrist/neck, misting in the air
  - Makeup (foundation, lipstick): blending onto skin, applying with brush/fingers
  - Other products: infer the natural usage from the reference image and brand description

Key details to capture about product interaction:
- What ACTION is the person performing? (applying, rubbing, massaging, spraying, etc.)
- Are there visible product effects on skin/hair appropriate to the product type?
  (suds, foam, cream residue, oil sheen, mist, etc.)
- Is the product partially hidden by the hand grip (natural hold) or fully displayed
  with the label facing camera (staged hold)?
- Are both hands involved in the action (one holding, one applying)?
- Is the person looking at the product or looking away naturally?

GOOD examples (different product types):
  - Body wash: "actively lathering across his chest, thick suds covering upper body,
    bar gripped naturally with fingers partially obscuring the label"
  - Hair serum: "gently pressing oil into her hair strands with fingertips, a few drops
    of golden serum visible on her palm, hair slightly glistening with product"
  - Face cream: "smoothing moisturizer across her cheek with upward strokes, a thin
    layer of cream visible on her skin, jar held loosely in the other hand"

BAD (any product): "holding the product at chest height with the label clearly visible
facing the camera" (this looks like an ad, NOT genuine usage)

═══════════════════════════════════════════════════════════════

You MUST carefully analyze the reference image and describe EXACTLY what you see:

1. ACTION & INTERACTION — What is the person DOING with the product? Describe the exact
   mid-action moment and the usage motion. Describe hand grip, finger positions, product
   orientation (natural grip, NOT label-facing-camera). Describe any visible product
   effects on skin/hair appropriate to the product type.

2. POSE & COMPOSITION — Describe the exact body pose, angle, framing, and camera
   distance. How much of the person is visible? What is the camera angle?

3. LIGHTING — Describe the EXACT lighting in the reference: direction (left, right, top,
   behind), quality (soft, hard, diffused), type (natural window, studio, golden hour,
   overhead), shadows (soft, harsh, none), highlights and rim light.

4. BACKGROUND & ENVIRONMENT — Describe the exact background: color, texture, blur level,
   any props, surfaces, or environmental elements visible.

5. COLOR & MOOD — Describe the exact color palette, color temperature (warm/cool/neutral),
   saturation level, contrast level, and overall mood/atmosphere.

6. SURFACE & TEXTURE — Describe any visible moisture, product residue, sheen, or texture
   on skin/hair that shows the product is being actively used. These details make it
   look like GENUINE USAGE, not a staged photo.

Write the prompt as a FAITHFUL DESCRIPTION of the reference image with the new product
swapped in. Do NOT invent new lighting, new backgrounds, new poses, or new styles.
The goal is a near-identical recreation with only the product changed.

Return ONLY a valid JSON object:
{
  "variations": [
    {
      "prompt": "Faithful description of the reference scene with natural product USAGE, not display",
      "negative_prompt": "product placement, product display, label facing camera, posed, staged, holding product up for camera, showcasing product, advertisement pose, stiff pose, unnatural grip, blurry, low quality, distorted, watermark, cartoon, illustration, anime, 3d render",
      "creative_direction": "2-3 word label describing the reference style e.g. 'Warm Natural' or 'Soft Candid'",
      "settings": {
        "lighting": "describe the ACTUAL lighting from the reference image",
        "lens_feel": "describe the ACTUAL lens feel from the reference image",
        "color_grading": "describe the ACTUAL color grading from the reference image",
        "mood": "describe the ACTUAL mood from the reference image",
        "aspect_ratio": "4:5"
      }
    }
  ]
}

No markdown, no explanation — just the JSON."""


def _resolve_path(image_path: str) -> Path | None:
    """Resolve a DB image path to a full filesystem path."""
    if not image_path:
        return None
    if image_path.startswith("/uploads/") or image_path.startswith("/generated/"):
        full_path = DATA_DIR / image_path.lstrip("/")
    else:
        full_path = Path(image_path)
    return full_path if full_path.exists() else None


def _load_image_as_base64(image_path: str) -> tuple[str | None, str]:
    """Load an image, re-encode to JPEG for Claude API compatibility.
    Returns (base64_data, media_type) tuple."""
    full_path = _resolve_path(image_path)
    if not full_path:
        return None, "image/jpeg"

    try:
        img = Image.open(full_path)

        if img.mode in ('RGBA', 'LA', 'P'):
            background = Image.new('RGB', img.size, (255, 255, 255))
            if img.mode == 'P':
                img = img.convert('RGBA')
            background.paste(img, mask=img.split()[-1] if img.mode in ('RGBA', 'LA') else None)
            img = background
        elif img.mode != 'RGB':
            img = img.convert('RGB')

        w, h = img.size
        max_dim = 1024
        if max(w, h) > max_dim:
            if w > h:
                img = img.resize((max_dim, int(h * max_dim / w)), Image.LANCZOS)
            else:
                img = img.resize((int(w * max_dim / h), max_dim), Image.LANCZOS)

        buf = io.BytesIO()
        img.save(buf, format='JPEG', quality=85)
        buf.seek(0)
        b64 = base64.standard_b64encode(buf.read()).decode("utf-8")
        return b64, "image/jpeg"

    except Exception as e:
        print(f"[prompt_builder] Failed to load image {image_path}: {e}")
        return None, "image/jpeg"


def build_variation_prompts(
    reference_image_path: str,
    product_image_path: str,
    user_prompt: str,
    brand_name: str = "",
    brand_description: str = "",
    num_variations: int = 2,
) -> list[dict]:
    """
    Use Claude to generate N unique, detailed image generation prompts.

    Returns:
        List of dicts, each with: prompt, negative_prompt, creative_direction, settings
    """
    if not ANTHROPIC_API_KEY:
        print("[prompt_builder] No ANTHROPIC_API_KEY — returning basic prompts")
        return _fallback_prompts(user_prompt, num_variations)

    client = Anthropic(api_key=ANTHROPIC_API_KEY)

    content = []

    # Add reference image
    ref_b64, ref_media = _load_image_as_base64(reference_image_path)
    if ref_b64:
        content.append({"type": "text", "text": "REFERENCE IMAGE — You MUST faithfully match this image's exact pose, lighting, background, color palette, camera angle, composition, and style. Pay special attention to HOW the person is USING the product (not just holding it) — describe the action, grip style, and any visible product effects on skin/hair:"})
        content.append({
            "type": "image",
            "source": {"type": "base64", "media_type": ref_media, "data": ref_b64}
        })

    # Add product image
    prod_b64, prod_media = _load_image_as_base64(product_image_path)
    if prod_b64:
        content.append({"type": "text", "text": "PRODUCT IMAGE — This is the new product to swap into the scene above. The AI model will see this image directly. Do NOT describe the product's appearance. The product should appear being ACTIVELY USED in the scene (gripped naturally, partially obscured by fingers, with visible usage effects appropriate to the product type) — NOT held up for display with the label facing the camera:"})
        content.append({
            "type": "image",
            "source": {"type": "base64", "media_type": prod_media, "data": prod_b64}
        })

    context = f"""## User Prompt
{user_prompt}

## Brand Context
- Brand Name: {brand_name or 'Not specified'}
- Brand Description: {brand_description or 'Not specified'}
(Use the brand description to understand the product category and determine the
appropriate usage action — do NOT default to soap/body-wash language for every product.)

## Request
Generate {num_variations} prompt(s).
CRITICAL RULES:
1. Analyze the reference image carefully — describe its EXACT style, pose, lighting,
   background, color palette, and composition.
2. The generated image must look nearly identical to the reference — ONLY the product changes.
3. The product must look like it is being GENUINELY USED with the appropriate action for
   its product type — NOT just held up for display. Describe the ACTION happening,
   the natural hand grip, and any visible product effects on skin/hair.
4. Do NOT invent new creative directions. FAITHFULLY MATCH the reference image.
5. The AI model will SEE both images — focus on describing the scene exactly as it appears."""

    content.append({"type": "text", "text": context})

    print(f"[prompt_builder] Calling Claude for {num_variations} prompt variation(s)...")

    message = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=3000,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": content}],
    )

    response_text = message.content[0].text.strip()

    if response_text.startswith("```"):
        lines = response_text.split("\n")
        lines = [l for l in lines if not l.startswith("```")]
        response_text = "\n".join(lines)

    try:
        data = json.loads(response_text)
        variations = data.get("variations", [])
        if not variations:
            raise ValueError("No variations in response")

        print(f"[prompt_builder] Claude generated {len(variations)} prompt variation(s)")
        for i, v in enumerate(variations):
            direction = v.get("creative_direction", "Unknown")
            print(f"  Var {i+1}: '{direction}'")

        return variations

    except (json.JSONDecodeError, ValueError) as e:
        print(f"[prompt_builder] Failed to parse Claude response: {e}")
        print(f"[prompt_builder] Raw response: {response_text[:200]}...")
        return _fallback_prompts(user_prompt, num_variations)


def _fallback_prompts(user_prompt: str, num_variations: int) -> list[dict]:
    """Generate basic prompts without Claude (fallback when no API key)."""
    variations = []
    for i in range(min(num_variations, 4)):
        variations.append({
            "prompt": (
                f"{user_prompt}. "
                f"Match the exact same pose, lighting, background, camera angle, and style "
                f"as the reference image. The person should be genuinely USING the product "
                f"with a natural action appropriate to the product type, "
                f"NOT just holding it up for display or showcasing the label. Natural grip, "
                f"natural interaction. Keep everything else identical. "
                f"Photorealistic, high quality, commercial product photography."
            ),
            "negative_prompt": "product placement, product display, label facing camera, posed, "
                               "staged, holding product up, showcasing product, advertisement pose, "
                               "different pose, different lighting, different background, "
                               "blurry, low quality, distorted, watermark, cartoon, illustration",
            "creative_direction": "Natural Usage",
            "settings": {
                "lighting": "match-reference",
                "lens_feel": "match-reference",
                "color_grading": "match-reference",
                "mood": "match-reference",
                "aspect_ratio": "4:5",
            }
        })

    return variations
