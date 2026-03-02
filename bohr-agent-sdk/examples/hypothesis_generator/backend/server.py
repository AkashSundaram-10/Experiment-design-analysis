#!/usr/bin/env python3
"""
FastAPI Backend for Experimental Design Agent
==============================================
Provides REST API endpoints for React frontend.
Streams Ollama responses in real-time using Server-Sent Events (SSE).
"""

import os
import json
import asyncio
import requests
from typing import List, Dict, Optional
from datetime import datetime
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from dotenv import load_dotenv

# Load environment
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

# Configuration
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3")
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "..", "output")
os.makedirs(OUTPUT_DIR, exist_ok=True)

app = FastAPI(title="Experimental Design Agent API")

# Enable CORS for React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─── Request Models ──────────────────────────────────────────────────────

class ExperimentRequest(BaseModel):
    topic: str
    max_papers: int = 3
    use_mock_data: bool = False


class HealthResponse(BaseModel):
    status: str
    ollama_available: bool
    models: List[str]


# ─── Mock Data for Testing ───────────────────────────────────────────────

MOCK_PAPERS = [
    {
        "title": "Deep Learning for Image Classification: A Comprehensive Survey",
        "abstract": "This paper surveys recent advances in deep learning for image classification, "
                   "comparing CNNs, Transformers, and hybrid architectures. Results show transformers "
                   "achieve 95% accuracy on ImageNet while CNNs reach 92%.",
        "authors": ["Smith, J.", "Doe, A.", "Johnson, B."],
        "source": "Bohrium",
        "citations": 342,
        "url": "https://example.com/paper1"
    },
    {
        "title": "Transformer Architecture Optimization for Computer Vision",
        "abstract": "We propose an optimized transformer architecture for vision tasks. "
                   "Our approach reduces computational cost by 40% while maintaining accuracy. "
                   "Experiments on CIFAR-10 and ImageNet show promising results.",
        "authors": ["Lee, K.", "Wang, L."],
        "source": "arXiv",
        "citations": 127,
        "url": "https://arxiv.org/abs/2024.12345"
    },
    {
        "title": "Convolutional Neural Networks: Recent Improvements and Applications",
        "abstract": "Recent improvements in CNN architectures including residual connections, "
                   "attention mechanisms, and efficient convolutions. We achieve state-of-the-art "
                   "on multiple benchmarks with reduced parameters.",
        "authors": ["Chen, Y.", "Zhang, H.", "Liu, M."],
        "source": "Bohrium",
        "citations": 256,
        "url": "https://example.com/paper3"
    }
]


# ─── Helper Functions ────────────────────────────────────────────────────

def check_ollama() -> Dict:
    """Check if Ollama is running and get available models"""
    try:
        response = requests.get(f"{OLLAMA_URL}/api/tags", timeout=5)
        if response.status_code == 200:
            data = response.json()
            models = [m.get("name", "unknown") for m in data.get("models", [])]
            return {
                "available": True,
                "models": models
            }
    except:
        pass
    
    return {
        "available": False,
        "models": []
    }


def fetch_bohrium_papers(query: str, max_results: int = 3) -> List[Dict]:
    """Fetch papers from Bohrium Science Navigator"""
    papers = []
    
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (compatible; ExperimentalDesignAgent/1.0)",
            "Accept": "application/json",
        }
        
        api_url = "https://bohrium.com/api/v1/paper/search"
        params = {
            "keyword": query,
            "page": 1,
            "page_size": max_results,
            "sort": "relevance",
        }
        
        response = requests.get(api_url, params=params, headers=headers, timeout=15)
        
        if response.status_code == 200:
            data = response.json()
            items = (
                data.get("data", {}).get("list", [])
                or data.get("data", [])
                or []
            )
            
            for item in items[:max_results]:
                papers.append({
                    "source": "Bohrium",
                    "title": item.get("title_en") or item.get("title", ""),
                    "authors": [a.get("name", str(a)) if isinstance(a, dict) else str(a)
                               for a in item.get("authors", [])],
                    "abstract": item.get("abstract_en") or item.get("abstract", ""),
                    "url": item.get("url", ""),
                    "citations": item.get("citation_count", 0),
                })
    except Exception as e:
        print(f"Bohrium search error: {e}")
    
    return papers


# ─── API Endpoints ───────────────────────────────────────────────────────

@app.get("/", response_model=dict)
async def root():
    """API root endpoint"""
    return {
        "name": "Experimental Design Agent API",
        "version": "1.0.0",
        "status": "running"
    }


@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Check API and Ollama health"""
    ollama_status = check_ollama()
    
    return {
        "status": "healthy" if ollama_status["available"] else "ollama_unavailable",
        "ollama_available": ollama_status["available"],
        "models": ollama_status["models"]
    }


@app.post("/api/search-papers")
async def search_papers(request: ExperimentRequest):
    """Search for research papers"""
    
    if request.use_mock_data:
        return {
            "papers": MOCK_PAPERS,
            "count": len(MOCK_PAPERS),
            "source": "mock"
        }
    
    # Generate search query
    query = request.topic[:100]  # Simple query from topic
    
    papers = fetch_bohrium_papers(query, request.max_papers)
    
    if not papers:
        # Fallback to mock data if API fails
        papers = MOCK_PAPERS[:request.max_papers]
    
    return {
        "papers": papers,
        "count": len(papers),
        "source": "bohrium" if papers else "mock"
    }


@app.post("/api/generate-design")
async def generate_design_stream(request: ExperimentRequest):
    """Generate experimental design with streaming response"""
    
    # Get papers
    if request.use_mock_data:
        papers = MOCK_PAPERS[:request.max_papers]
    else:
        papers = fetch_bohrium_papers(request.topic, request.max_papers)
        if not papers:
            papers = MOCK_PAPERS[:request.max_papers]
    
    # Create prompt
    prompt = f"""Design an experiment for: "{request.topic}"

Based on these research papers:
{json.dumps(papers, indent=2)}

Provide a comprehensive experimental design (400-600 words) with:

## 1. HYPOTHESIS
State a clear, testable hypothesis based on the research gaps.

## 2. VARIABLES
- **Independent Variable**: What will be manipulated
- **Dependent Variable**: What will be measured  
- **Control Variables**: What must remain constant

## 3. METHODOLOGY
Step-by-step experimental procedure (5-7 steps)

## 4. EXPECTED OUTCOMES
Predicted results and their implications

## 5. LIMITATIONS
Potential limitations and how to address them

Be specific, scientific, and well-structured."""

    async def event_generator():
        """Generate Server-Sent Events stream"""
        try:
            # Send initial event
            yield f"data: {json.dumps({'type': 'start', 'message': 'Starting generation...'})}\n\n"
            
            # Send papers info
            yield f"data: {json.dumps({'type': 'papers', 'papers': papers, 'count': len(papers)})}\n\n"
            
            # Call Ollama with streaming
            payload = {
                "model": OLLAMA_MODEL,
                "prompt": prompt,
                "temperature": 0.3,
                "stream": True
            }
            
            response = requests.post(
                f"{OLLAMA_URL}/api/generate",
                json=payload,
                stream=True,
                timeout=300
            )
            
            if response.status_code != 200:
                yield f"data: {json.dumps({'type': 'error', 'message': f'Ollama error: {response.status_code}'})}\n\n"
                return
            
            full_text = ""
            
            # Stream chunks
            for line in response.iter_lines():
                if line:
                    try:
                        chunk_data = json.loads(line)
                        text_chunk = chunk_data.get("response", "")
                        full_text += text_chunk
                        
                        # Send chunk to frontend
                        yield f"data: {json.dumps({'type': 'chunk', 'text': text_chunk})}\n\n"
                        
                        if chunk_data.get("done", False):
                            break
                            
                    except json.JSONDecodeError:
                        continue
            
            # Send completion event
            yield f"data: {json.dumps({'type': 'complete', 'full_text': full_text})}\n\n"
            
            # Save to file
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            safe_topic = "".join(c if c.isalnum() else "_" for c in request.topic)[:50]
            output_file = os.path.join(OUTPUT_DIR, f"design_{safe_topic}_{timestamp}.txt")
            
            with open(output_file, "w", encoding="utf-8") as f:
                f.write(f"Experimental Design\n")
                f.write(f"Topic: {request.topic}\n")
                f.write(f"Generated: {datetime.now().isoformat()}\n")
                f.write(f"\n{'='*70}\n\n")
                f.write(full_text)
            
            yield f"data: {json.dumps({'type': 'saved', 'file': output_file})}\n\n"
            
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"
    
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        }
    )


if __name__ == "__main__":
    import uvicorn
    print("\n" + "="*70)
    print("🚀 Starting Experimental Design Agent API")
    print("="*70)
    print(f"Backend: http://localhost:8000")
    print(f"API Docs: http://localhost:8000/docs")
    print(f"Ollama: {OLLAMA_URL}")
    print("="*70 + "\n")
    
    uvicorn.run(app, host="0.0.0.0", port=8000)
