# Document Tagging Module

AI-powered document processing pipeline with LLM tagging, chunking, and vectorization.

## Features
- Document text extraction (PDF, DOCX, etc.)
- LLM-based document tagging
- Intelligent chunking
- Vector embeddings with Qdrant
- Prefect workflow orchestration

## Setup

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Configure Environment
Create a `.env` file in the project root:
```env
# OpenAI
OPENAI_API_KEY=your_openai_api_key_here
LLM_MODEL=gpt-4o-mini
EMBEDDING_MODEL=text-embedding-3-small

# Qdrant
QDRANT_HOST=localhost
QDRANT_PORT=6333
VECTOR_SIZE=1536
RECREATE_QDRANT=false

# Chunking
CHUNK_SIZE=1000
CHUNK_OVERLAP=200

# Database (PostgreSQL)
DATABASE_URL=postgresql://user:password@localhost:5432/dbname
```

### 3. Start Services

#### Start Qdrant
```bash
docker-compose up -d
```

#### Start Prefect Server
**Option A: In a separate terminal (recommended)**
```bash
prefect server start
```

**Option B: Skip Prefect Server (for testing)**
Run the simple pipeline instead (see below).

## Usage

### Running with Prefect

**Terminal 1 - Start Prefect Server:**
```bash
prefect server start
```

**Terminal 2 - Run the Flow:**
```bash
python src/workflows/prefect_flow.py
```

Or update the file path in `prefect_flow.py` line 346:
```python
file_path = r"C:\path\to\your\document.docx"
```

### Running without Prefect (Simple Pipeline)

Use the `document_pipeline.py` directly:
```python
from src.document_pipeline import DocumentPipeline

pipeline = DocumentPipeline()
result = pipeline.process_document(
    file_path="path/to/document.docx",
    user_id="user_123",
    space_id="space_456"
)
print(result)
```

## API Server

Start the FastAPI server:
```bash
uvicorn src.api.main:app --reload --port 8000
```

API will be available at: http://localhost:8000/docs

## Testing

Run tests:
```bash
pytest tests/
```

## Troubleshooting

### Prefect Server Issues
If you encounter database migration errors with Prefect:

```bash
# Reset Prefect database
prefect server database reset -y

# Or reinstall Prefect
pip uninstall prefect -y
pip install prefect
```

### Import Errors
Make sure you're running from the project root and the virtual environment is activated:
```bash
cd DOCUMENT_TAGGING_MODULE
source venv/bin/activate  # Linux/Mac
# or
.\venv\Scripts\activate  # Windows
```

### Qdrant Connection Issues
Check if Qdrant is running:
```bash
docker ps
```

Restart Qdrant:
```bash
docker-compose restart
```

## Architecture

```
Document Upload
    ↓
Text Extraction
    ↓
┌─────────────┬──────────────┐
│             │              │
LLM Tagging   Chunking   (Parallel)
│             │              │
└─────────────┴──────────────┘
    ↓
Vectorization
    ↓
Store in Qdrant + PostgreSQL
```

## Project Structure

```
DOCUMENT_TAGGING_MODULE/
├── src/
│   ├── api/              # FastAPI endpoints
│   ├── components/       # Core processing components
│   ├── core/            # Database and config
│   ├── workflows/       # Prefect flows
│   └── document_pipeline.py
├── tests/
├── config/
├── docker-compose.yml
└── requirements.txt
```


