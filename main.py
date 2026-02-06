import os
from dotenv import load_dotenv

# 1. LOAD THE ENVIRONMENT VARIABLES FIRST!
load_dotenv()

# 2. THEN import FastAPI and your custom routers
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from routers import slides, generate, bpmn

# Ensure directories exist
os.makedirs("./temp/outputs", exist_ok=True)

app = FastAPI(title="Fiche Process Automation")

# Include Routers
app.include_router(slides.router, prefix="/api/slides", tags=["Slides"])
app.include_router(generate.router, prefix="/api/generate", tags=["Generate"])
app.include_router(bpmn.router, prefix="/api/bpmn", tags=["BPMN"])

# Mount static frontend
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
async def root():
    return FileResponse("static/index.html")