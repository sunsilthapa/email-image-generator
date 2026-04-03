from fastapi import APIRouter, UploadFile, File, Form
from app.database import get_db
from app.config import UPLOADS_DIR
import shutil
from pathlib import Path

router = APIRouter(tags=["templates"])


@router.get("/clients/{client_id}/templates")
def list_templates(client_id: int):
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM reference_templates WHERE client_id = ? ORDER BY created_at DESC",
                            (client_id,)).fetchall()
        return [dict(r) for r in rows]


@router.post("/clients/{client_id}/templates")
async def upload_template(client_id: int, file: UploadFile = File(...), name: str = Form("")):
    client_dir = UPLOADS_DIR / str(client_id) / "templates"
    client_dir.mkdir(parents=True, exist_ok=True)

    safe_name = file.filename.replace(" ", "_")
    ext = Path(file.filename).suffix or ".png"
    filepath = client_dir / safe_name

    counter = 1
    while filepath.exists():
        filepath = client_dir / f"{Path(safe_name).stem}_{counter}{ext}"
        counter += 1

    with open(filepath, "wb") as f:
        shutil.copyfileobj(file.file, f)

    rel_path = f"/uploads/{client_id}/templates/{filepath.name}"
    display_name = name or Path(file.filename).stem

    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO reference_templates (client_id, name, image_path) VALUES (?, ?, ?)",
            (client_id, display_name, rel_path))
        return {"id": cur.lastrowid, "name": display_name, "image_path": rel_path}


@router.delete("/clients/{client_id}/templates/{template_id}")
def delete_template(client_id: int, template_id: int):
    with get_db() as conn:
        conn.execute("DELETE FROM reference_templates WHERE id = ? AND client_id = ?",
                     (template_id, client_id))
    return {"ok": True}
