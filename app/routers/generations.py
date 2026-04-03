import json
import threading
import traceback
from fastapi import APIRouter, HTTPException
from app.database import get_db
from app.models import GenerateRequest
from app.config import DATA_DIR

router = APIRouter(tags=["generations"])


# -- Start Generation --

@router.post("/clients/{client_id}/generate")
def start_generation(client_id: int, data: GenerateRequest):
    with get_db() as conn:
        client = conn.execute("SELECT id FROM clients WHERE id = ?", (client_id,)).fetchone()
        if not client:
            raise HTTPException(404, "Client not found")

        if not data.reference_template_ids:
            raise HTTPException(400, "At least one reference image is required")

        # Validate all reference IDs exist
        for rid in data.reference_template_ids:
            ref = conn.execute("SELECT id FROM reference_templates WHERE id = ? AND client_id = ?",
                               (rid, client_id)).fetchone()
            if not ref:
                raise HTTPException(404, f"Reference template {rid} not found")

        prod = conn.execute("SELECT id FROM brand_assets WHERE id = ? AND client_id = ?",
                            (data.product_asset_id, client_id)).fetchone()
        if not prod:
            raise HTTPException(404, "Product asset not found")

        num_var = max(1, min(4, data.num_variations))
        num_refs = len(data.reference_template_ids)
        total_images = num_refs * num_var

        cur = conn.execute("""
            INSERT INTO generations (client_id, reference_template_ids, product_asset_id,
                                     prompt, num_variations, total_images, status)
            VALUES (?, ?, ?, ?, ?, ?, 'pending')
        """, (
            client_id,
            json.dumps(data.reference_template_ids),
            data.product_asset_id,
            data.prompt,
            num_var,
            total_images,
        ))
        generation_id = cur.lastrowid

    thread = threading.Thread(
        target=_run_generation_thread,
        args=(generation_id,),
        daemon=True,
    )
    thread.start()

    return {"id": generation_id, "status": "generating", "total_images": total_images}


def _run_generation_thread(generation_id: int):
    try:
        from app.services.prompt_builder import build_variation_prompts
        from app.services.gemini_generator import generate_with_prompts, save_generated_image

        with get_db() as conn:
            gen = dict(conn.execute("SELECT * FROM generations WHERE id = ?",
                                    (generation_id,)).fetchone())
            prod = conn.execute("SELECT image_path FROM brand_assets WHERE id = ?",
                                (gen["product_asset_id"],)).fetchone()

            # Load all selected references
            ref_ids = json.loads(gen.get("reference_template_ids", "[]") or "[]")
            references = []
            for rid in ref_ids:
                row = conn.execute("SELECT * FROM reference_templates WHERE id = ?", (rid,)).fetchone()
                if row:
                    references.append(dict(row))

            brand = conn.execute("SELECT brand_name, brand_description FROM brand_kits WHERE client_id = ?",
                                 (gen["client_id"],)).fetchone()
            brand_name = brand["brand_name"] if brand else ""
            brand_desc = brand["brand_description"] if brand else ""

            conn.execute("UPDATE generations SET status = 'generating' WHERE id = ?",
                         (generation_id,))

        if not references:
            raise ValueError("No valid reference images found")

        num_var = gen["num_variations"]
        total = len(references) * num_var

        print(f"[gen {generation_id}] Starting: {len(references)} refs x {num_var} var = {total} images")
        print(f"[gen {generation_id}] Product: {prod['image_path']}")
        print(f"[gen {generation_id}] Prompt: {gen['prompt'][:100]}...")

        variation_num = 0

        for ref_idx, ref in enumerate(references):
            ref_label = ref.get("name", f"Ref {ref_idx + 1}")
            print(f"[gen {generation_id}] === Reference {ref_idx + 1}/{len(references)}: {ref_label} ===")

            # Step 1: Claude builds unique prompts for this reference
            print(f"[gen {generation_id}] Building {num_var} prompts for '{ref_label}'...")
            variation_prompts = build_variation_prompts(
                reference_image_path=ref["image_path"],
                product_image_path=prod["image_path"],
                user_prompt=gen["prompt"],
                brand_name=brand_name,
                brand_description=brand_desc,
                num_variations=num_var,
            )

            # Step 2: Generate images for this reference
            print(f"[gen {generation_id}] Generating {len(variation_prompts)} images for '{ref_label}'...")
            results = generate_with_prompts(
                reference_image_path=ref["image_path"],
                product_image_path=prod["image_path"],
                variation_prompts=variation_prompts,
            )

            # Step 3: Save results for this reference
            with get_db() as conn:
                for i, result in enumerate(results):
                    variation_num += 1
                    path = save_generated_image(
                        image_bytes=result["image_bytes"],
                        client_id=gen["client_id"],
                        generation_id=generation_id,
                        variation_number=variation_num,
                    )
                    prompt_data = result["prompt_data"]
                    direction = prompt_data.get("creative_direction", "")
                    conn.execute("""
                        INSERT INTO generated_images
                        (generation_id, variation_number, image_path, prompt_json,
                         creative_direction, reference_name)
                        VALUES (?, ?, ?, ?, ?, ?)
                    """, (
                        generation_id, variation_num, path,
                        json.dumps(prompt_data),
                        direction,
                        ref_label,
                    ))

            print(f"[gen {generation_id}] Reference '{ref_label}' done: {len(results)} images")

        # Mark complete
        with get_db() as conn:
            conn.execute("UPDATE generations SET status = 'completed' WHERE id = ?",
                         (generation_id,))

        print(f"[gen {generation_id}] Completed: {variation_num} total images")

    except Exception as e:
        print(f"[gen {generation_id}] FAILED: {e}")
        traceback.print_exc()
        with get_db() as conn:
            conn.execute("UPDATE generations SET status = 'failed', error_message = ? WHERE id = ?",
                         (str(e), generation_id))


# -- Poll Status --

@router.get("/generations/{generation_id}/status")
def get_generation_status(generation_id: int):
    with get_db() as conn:
        gen = conn.execute("SELECT status, total_images, num_variations, error_message FROM generations WHERE id = ?",
                           (generation_id,)).fetchone()
        if not gen:
            raise HTTPException(404, "Generation not found")

        completed = conn.execute(
            "SELECT COUNT(*) as c FROM generated_images WHERE generation_id = ?",
            (generation_id,),
        ).fetchone()["c"]

        total = gen["total_images"] if gen["total_images"] else gen["num_variations"]

        return {
            "status": gen["status"],
            "total": total,
            "completed": completed,
            "error": gen["error_message"] if gen["status"] == "failed" else "",
        }


# -- Get Results --

@router.get("/generations/{generation_id}")
def get_generation(generation_id: int):
    with get_db() as conn:
        gen = conn.execute("SELECT * FROM generations WHERE id = ?",
                           (generation_id,)).fetchone()
        if not gen:
            raise HTTPException(404, "Generation not found")

        images = conn.execute(
            "SELECT * FROM generated_images WHERE generation_id = ? ORDER BY variation_number",
            (generation_id,),
        ).fetchall()

        result = dict(gen)
        result["images"] = [dict(img) for img in images]
        return result


# -- List Generations --

@router.get("/clients/{client_id}/generations")
def list_generations(client_id: int):
    with get_db() as conn:
        gens = conn.execute(
            "SELECT * FROM generations WHERE client_id = ? ORDER BY created_at DESC",
            (client_id,),
        ).fetchall()

        results = []
        for gen in gens:
            g = dict(gen)
            images = conn.execute(
                "SELECT * FROM generated_images WHERE generation_id = ? ORDER BY variation_number",
                (g["id"],),
            ).fetchall()
            g["images"] = [dict(img) for img in images]
            results.append(g)

        return results


# -- Toggle Favorite --

@router.put("/generated-images/{image_id}/favorite")
def toggle_favorite(image_id: int):
    with get_db() as conn:
        row = conn.execute("SELECT is_favorite FROM generated_images WHERE id = ?",
                           (image_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Image not found")
        new_val = 0 if row["is_favorite"] else 1
        conn.execute("UPDATE generated_images SET is_favorite = ? WHERE id = ?",
                     (new_val, image_id))
        return {"is_favorite": bool(new_val)}


# -- Delete Generation --

@router.delete("/generations/{generation_id}")
def delete_generation(generation_id: int):
    with get_db() as conn:
        conn.execute("DELETE FROM generated_images WHERE generation_id = ?", (generation_id,))
        conn.execute("DELETE FROM generations WHERE id = ?", (generation_id,))
    return {"ok": True}
