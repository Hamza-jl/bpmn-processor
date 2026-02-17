import os
import uuid
import base64
from pathlib import Path
from fastapi import APIRouter, UploadFile, File, HTTPException
from pydantic import BaseModel
from typing import Optional
from services.bpmn_parser import extract_processes_from_bpmn
from services.llm_service import analyze_bpmn_xml
from services.docx_service import build_fiche_process

router = APIRouter()
OUTPUT_DIR = Path(os.environ.get("OUTPUT_DIR", "temp/outputs"))
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

class BpmnProcessInfo(BaseModel):
    id: str
    title: str
    image_b64: Optional[str] = None

class BpmnGenerateRequest(BaseModel):
    xml_content: str
    processes: list[BpmnProcessInfo]

@router.post("/upload")
async def upload_bpmn(file: UploadFile = File(...)):
    if not file.filename.endswith((".bpmn", ".xml")):
        raise HTTPException(status_code=400, detail="Fichier BPMN requis.")
    content = await file.read()
    xml_string = content.decode("utf-8")
    processes = extract_processes_from_bpmn(xml_string)
    return {"xml_content": xml_string, "processes": processes}

@router.post("/generate")
async def generate_bpmn_doc(req: BpmnGenerateRequest):
    if not req.processes:
        raise HTTPException(status_code=400, detail="Aucun processus sélectionné.")

    results = []
    job_id = str(uuid.uuid4())          # ← full UUID, never truncated
    session_dir = f"./temp/{job_id}"
    os.makedirs(session_dir, exist_ok=True)

    for proc in req.processes:
        img_path = f"{session_dir}/{proc.id}.png"
        if proc.image_b64:
            try:
                img_data = base64.b64decode(proc.image_b64.split(",")[1])
                with open(img_path, "wb") as f:
                    f.write(img_data)
            except Exception:
                pass

        try:
            data = analyze_bpmn_xml(req.xml_content, proc.id, proc.title)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Erreur LLM: {str(e)}")

        results.append({
            "data": data,
            "image_path": img_path if os.path.exists(img_path) else None
        })

    output_path = OUTPUT_DIR / f"Fiche_Process_{job_id}.docx"  # ← consistent naming
    try:
        build_fiche_process(results, str(output_path))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur génération Word: {str(e)}")

    return {
        "job_id": job_id,                                        # ← plain UUID only
        "download_url": f"/api/generate/download/{job_id}",     # ← matches download endpoint
    }