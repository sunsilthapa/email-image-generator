from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from app.database import get_db
from app.models import BrandKitUpdate
from app.config import UPLOADS_DIR
import shutil
from pathlib import Path

router = APIRouter(tags=["brands"])


# -- Brand Kit --

@router.get("/clients/{client_id}/brand")
def get_brand(client_id: int):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM brand_kits WHERE client_id = ?", (client_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Brand kit not found")
        return dict(row)


@router.put("/clients/{client_id}/brand")
def update_brand(client_id: int, data: BrandKitUpdate):
    with get_db() as conn:
        conn.execute("""
            UPDATE brand_kits SET brand_name = ?, brand_description = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE client_id = ?
        """, (data.brand_name, data.brand_description, client_id))
        return {"ok": True}


@router.post("/clients/{client_id}/brand/logo")
async def upload_logo(client_id: int, file: UploadFile = File(...)):
    client_dir = UPLOADS_DIR / str(client_id)
    client_dir.mkdir(parents=True, exist_ok=True)

    ext = Path(file.filename).suffix or ".png"
    filename = f"logo{ext}"
    filepath = client_dir / filename

    with open(filepath, "wb") as f:
        shutil.copyfileobj(file.file, f)

    rel_path = f"/uploads/{client_id}/{filename}"
    with get_db() as conn:
        conn.execute("UPDATE brand_kits SET logo_path = ?, updated_at = CURRENT_TIMESTAMP WHERE client_id = ?",
                     (rel_path, client_id))
    return {"path": rel_path}


@router.delete("/clients/{client_id}/brand")
def reset_brand(client_id: int):
    with get_db() as conn:
        conn.execute("""
            UPDATE brand_kits SET brand_name = '', brand_description = '', logo_path = '',
                updated_at = CURRENT_TIMESTAMP
            WHERE client_id = ?
        """, (client_id,))
    return {"ok": True}


# -- Product Assets --

@router.get("/clients/{client_id}/assets")
def list_assets(client_id: int):
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM brand_assets WHERE client_id = ? ORDER BY created_at DESC",
                            (client_id,)).fetchall()
        return [dict(r) for r in rows]


@router.post("/clients/{client_id}/assets/upload")
async def upload_asset(client_id: int, file: UploadFile = File(...), name: str = Form("")):
    client_dir = UPLOADS_DIR / str(client_id) / "assets"
    client_dir.mkdir(parents=True, exist_ok=True)

    ext = Path(file.filename).suffix or ".png"
    safe_name = file.filename.replace(" ", "_")
    filepath = client_dir / safe_name

    counter = 1
    while filepath.exists():
        filepath = client_dir / f"{Path(safe_name).stem}_{counter}{ext}"
        counter += 1

    with open(filepath, "wb") as f:
        shutil.copyfileobj(file.file, f)

    rel_path = f"/uploads/{client_id}/assets/{filepath.name}"
    display_name = name or Path(file.filename).stem

    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO brand_assets (client_id, name, image_path) VALUES (?, ?, ?)",
            (client_id, display_name, rel_path))
        return {"id": cur.lastrowid, "name": display_name, "image_path": rel_path}


@router.delete("/clients/{client_id}/assets/{asset_id}")
def delete_asset(client_id: int, asset_id: int):
    with get_db() as conn:
        conn.execute("DELETE FROM brand_assets WHERE id = ? AND client_id = ?", (asset_id, client_id))
    return {"ok": True}
