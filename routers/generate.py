"""
routers/generate.py
Handles POST /api/generate — orchestrates vision analysis + docx generation.
"""

import base64
import uuid
import os
from pathlib import Path
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import Optional
from services.pptx_service import get_slide_image_path
from services.vision_service import analyze_slide
from services.docx_service import build_fiche_process

router = APIRouter()

OUTPUT_DIR = Path(os.environ.get("OUTPUT_DIR", "temp/outputs"))
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


class GenerateRequest(BaseModel):
    session_id: str
    selected_slides: list[int]
    bpmn_content_b64: Optional[str] = None   # base64-encoded .bpmn XML, optional


@router.post("")
async def generate(req: GenerateRequest):
    if not req.selected_slides:
        raise HTTPException(status_code=400, detail="Aucune diapositive sélectionnée.")

    # Decode BPMN bytes once (same file applies to all selected slides)
    bpmn_bytes: Optional[bytes] = None
    if req.bpmn_content_b64:
        try:
            bpmn_bytes = base64.b64decode(req.bpmn_content_b64)
        except Exception:
            # If decoding fails, proceed without BPMN
            bpmn_bytes = None

    results = []
    for slide_index in req.selected_slides:
        try:
            image_path = get_slide_image_path(req.session_id, slide_index)
        except FileNotFoundError:
            raise HTTPException(
                status_code=404,
                detail=f"Image de la diapositive {slide_index} introuvable. Re-uploadez le fichier."
            )

        try:
            data = analyze_slide(str(image_path), bpmn_content=bpmn_bytes)
        except Exception as e:
            raise HTTPException(
                status_code=500,
                detail=f"Erreur GPT-4o sur la diapositive {slide_index}: {str(e)}"
            )

        results.append({
            "data": data,
            "image_path": str(image_path),
        })

    # Build the Word document
    job_id = str(uuid.uuid4())
    output_path = OUTPUT_DIR / f"Fiche_Process_{job_id}.docx"

    try:
        build_fiche_process(results, str(output_path))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur génération Word: {str(e)}")

    return {
        "job_id": job_id,
        "download_url": f"/api/generate/download/{job_id}",
    }


@router.get("/download/{job_id}")
def download(job_id: str):
    # Sanitize job_id — must be a UUID, no path traversal
    if not job_id.replace("-", "").isalnum():
        raise HTTPException(status_code=400, detail="job_id invalide.")

    path = OUTPUT_DIR / f"Fiche_Process_{job_id}.docx"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Fichier non trouvé ou expiré.")

    return FileResponse(
        path=str(path),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename=f"Fiche_Process_{job_id}.docx",
    )