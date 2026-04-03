from pydantic import BaseModel
from typing import Optional, List


class ClientCreate(BaseModel):
    name: str


class ClientRename(BaseModel):
    name: str


class BrandKitUpdate(BaseModel):
    brand_name: str = ""
    brand_description: str = ""


class GenerateRequest(BaseModel):
    reference_template_ids: List[int]
    product_asset_id: int
    prompt: str = "Replace the product in this image with the brand's product. Keep the same pose, lighting, and background."
    num_variations: int = 2  # Variations PER reference image
