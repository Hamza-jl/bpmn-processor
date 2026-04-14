# BPMN Processor

FastAPI backend for generating "Fiche Process" Word documents from BPMN diagrams or PowerPoint slides. Built for process documentation workflows at Devoteam.

## What it does

Two input modes:

**From BPMN files** — upload a `.bpmn` or `.xml` file. The API parses the processes, sends each one to GPT-4o for analysis, and produces a structured Word document per process.

**From PPTX slides** — upload a PowerPoint file. The app converts each slide to an image, identifies slides that contain diagrams, and runs the same GPT-4o vision analysis to extract process information and generate the documents.

Output is a `.docx` file following the standard Fiche Process format (process name, description, actors, inputs/outputs, steps).

## Stack

- Python / FastAPI
- OpenAI GPT-4o (vision)
- python-pptx for slide parsing and image conversion
- python-docx for Word generation
- HTML/JS frontend served as a static file

## Setup

```
pip install -r requirements.txt
```

Add a `.env` file:

```
OPENAI_API_KEY=your_key_here
```

Start the server:

```
uvicorn main:app --reload
```

The frontend is available at `http://localhost:8000`. Generated documents are saved to `temp/outputs/`.

## API

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/bpmn/upload` | Upload and parse a BPMN/XML file |
| POST | `/api/bpmn/generate` | Generate Word docs from parsed processes |
| POST | `/api/slides/upload` | Upload a PPTX and extract slide info |
| POST | `/api/generate/from-slides` | Generate Word docs from selected slides |
