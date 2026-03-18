"""
services/pptx_service.py
Handles PPTX conversion to images and slide metadata extraction.
"""

import os
import subprocess
from pathlib import Path
from pptx import Presentation
from pptx.util import Inches
from PIL import Image

TEMP_DIR = os.environ.get("TEMP_DIR", "./temp")

# --- WINDOWS PATHS ---
# Verify these match the exact locations on your C: drive
LIBREOFFICE_PATH = r"C:\Program Files\LibreOffice\program\soffice.exe"
POPPLER_PATH = r"C:\poppler\poppler-25.12.0\Library\bin"  # Update this if your bin folder is different

def convert_pptx_to_images(pptx_path: str, session_dir: str) -> None:
    """
    Convert each slide of a PPTX to a PNG image using LibreOffice.
    Saves images as slide_0.png, slide_1.png, ... in session_dir.
    
    Requires LibreOffice installed and on PATH.
    """
    # Step 1: Convert PPTX → PDF via LibreOffice
    result = subprocess.run(
        [
            LIBREOFFICE_PATH,
            "--headless",
            "--convert-to", "pdf",
            "--outdir", session_dir,
            pptx_path,
        ],
        capture_output=True,
        text=True,
    )

    pdf_path = os.path.join(session_dir, "input.pdf")
    if not os.path.exists(pdf_path):
        # LibreOffice may name it differently — find any pdf in session_dir
        pdfs = list(Path(session_dir).glob("*.pdf"))
        if not pdfs:
            raise RuntimeError(
                f"LibreOffice failed to convert PPTX to PDF.\n"
                f"stdout: {result.stdout}\nstderr: {result.stderr}\n"
                "Make sure LibreOffice is installed at the specified LIBREOFFICE_PATH."
            )
        pdf_path = str(pdfs[0])

    # Step 2: Convert PDF pages → PNG images via pdf2image
    try:
        from pdf2image import convert_from_path
    except ImportError:
        raise RuntimeError(
            "pdf2image is not installed. Run: pip install pdf2image\n"
            "Also ensure Poppler is installed and configured."
        )

    # Convert the PDF to images, telling pdf2image exactly where Poppler is
    pages = convert_from_path(pdf_path, dpi=300, poppler_path=POPPLER_PATH)
    for i, page in enumerate(pages):
        out_path = os.path.join(session_dir, f"slide_{i}.png")
        page.save(out_path, "PNG")


def extract_slides_info(pptx_path: str, session_id: str) -> list[dict]:
    """
    Extract metadata for each slide: title, has_diagram, thumbnail_url.
    Returns a list of SlideInfo-compatible dicts.
    """
    prs = Presentation(pptx_path)
    slides_info = []

    for i, slide in enumerate(prs.slides):
        # Extract title
        title = _get_slide_title(slide) or f"Diapositive {i + 1}"

        # Heuristic: does the slide likely contain a diagram?
        has_diagram = _slide_has_diagram(slide)

        slides_info.append({
            "index": i,
            "title": title,
            "has_diagram": has_diagram,
            "thumbnail_url": f"/api/slides/thumbnail/{session_id}/{i}",
        })

    return slides_info


def get_slide_image_path(session_id: str, slide_index: int) -> Path:
    """
    Return the Path to a slide's PNG image.
    Raises FileNotFoundError if the image does not exist.
    """
    path = Path(TEMP_DIR) / session_id / f"slide_{slide_index}.png"
    if not path.exists():
        raise FileNotFoundError(
            f"Slide image not found: {path}. "
            "The session may have expired or the file was not uploaded correctly."
        )
    return path


# ── Helpers ────────────────────────────────────────────────────────────────────

def _get_slide_title(slide) -> str:
    """Try to extract a title from the slide's title placeholder."""
    try:
        if slide.shapes.title and slide.shapes.title.text.strip():
            return slide.shapes.title.text.strip()
    except Exception:
        pass

    # Fall back: first text box with content
    for shape in slide.shapes:
        if shape.has_text_frame:
            text = shape.text_frame.text.strip()
            if text:
                return text[:60]  # truncate long titles

    return ""


def _slide_has_diagram(slide) -> bool:
    """
    Heuristic to detect whether a slide likely contains a BPMN/flow diagram.
    Checks for: many connector shapes, grouped shapes, or SmartArt.
    """
    connector_count = 0
    shape_count = 0

    for shape in slide.shapes:
        shape_count += 1
        shape_type = str(shape.shape_type)

        # Connectors / lines (type 6 in python-pptx)
        if shape_type == "6" or "LINE" in shape_type.upper() or "CONNECTOR" in shape_type.upper():
            connector_count += 1

        # SmartArt / grouped shapes suggest diagrams
        if shape_type in ("10", "6"):  # GROUP or LINE
            return True

    # If there are multiple connectors, likely a flow diagram
    if connector_count >= 2:
        return True

    # If many shapes on the slide (typical of BPMN swimlane diagrams)
    if shape_count >= 8:
        return True

    return False