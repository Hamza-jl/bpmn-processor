import os
import shutil
import uuid
from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from services.pptx_service import extract_slides_info, convert_pptx_to_images

router = APIRouter()

class SlideInfo(BaseModel):
    index: int
    title: str
    has_diagram: bool
    thumbnail_url: str

class UploadResponse(BaseModel):
    session_id: str
    slide_count: int
    slides: list[SlideInfo]

@router.post("/upload", response_model=UploadResponse)
async def upload_pptx(file: UploadFile = File(...)):
    if not file.filename.endswith(".pptx"):
        raise HTTPException(status_code=400, detail="Only .pptx files are supported.")
    
    session_id = str(uuid.uuid4())
    session_dir = f"./temp/{session_id}"
    os.makedirs(session_dir, exist_ok=True)
    
    file_path = f"{session_dir}/input.pptx"
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
        
    # Process PPTX
    try:
        convert_pptx_to_images(file_path, session_dir)
        slide_data = extract_slides_info(file_path, session_id)
        return UploadResponse(session_id=session_id, slide_count=len(slide_data), slides=slide_data)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/thumbnail/{session_id}/{slide_index}")
async def get_thumbnail(session_id: str, slide_index: int):
    path = f"./temp/{session_id}/slide_{slide_index}.png"
    if os.path.exists(path):
        return FileResponse(path)
    raise HTTPException(status_code=404, detail="Thumbnail not found")

@router.get("/preview/{session_id}/{slide_index}")
async def get_preview(session_id: str, slide_index: int):
    # For simplicity, returning the same PNG. In production, you might generate a separate higher-res image.
    path = f"./temp/{session_id}/slide_{slide_index}.png"
    if os.path.exists(path):
        return FileResponse(path)
    raise HTTPException(status_code=404, detail="Preview not found")