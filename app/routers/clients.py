from fastapi import APIRouter, HTTPException
from app.database import get_db
from app.models import ClientCreate, ClientRename

router = APIRouter(tags=["clients"])


@router.get("/clients")
def list_clients():
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM clients ORDER BY name").fetchall()
        return [dict(r) for r in rows]


@router.post("/clients")
def create_client(data: ClientCreate):
    with get_db() as conn:
        try:
            cur = conn.execute("INSERT INTO clients (name) VALUES (?)", (data.name,))
            client_id = cur.lastrowid
            conn.execute("INSERT INTO brand_kits (client_id, brand_name) VALUES (?, ?)",
                         (client_id, data.name))
            return {"id": client_id, "name": data.name}
        except Exception:
            raise HTTPException(400, "Client name already exists")


@router.put("/clients/{client_id}")
def rename_client(client_id: int, data: ClientRename):
    with get_db() as conn:
        conn.execute("UPDATE clients SET name = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                     (data.name, client_id))
        return {"id": client_id, "name": data.name}


@router.delete("/clients/{client_id}")
def delete_client(client_id: int):
    with get_db() as conn:
        conn.execute("DELETE FROM clients WHERE id = ?", (client_id,))
        return {"ok": True}
