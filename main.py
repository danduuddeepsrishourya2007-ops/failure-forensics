import os
import time
import json
import numpy as np
import faiss
from fastapi import FastAPI
from pydantic import BaseModel
from supabase import create_client
from groq import Groq
from dotenv import load_dotenv
from sentence_transformers import SentenceTransformer

load_dotenv()

app = FastAPI()

SUPABASE_URL = os.environ["SUPABASE_URL"]
SUPABASE_KEY = os.environ["SUPABASE_KEY"]
GROQ_API_KEY = os.environ["GROQ_API_KEY"]

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)
groq_client = Groq(api_key=GROQ_API_KEY)
embedder = SentenceTransformer("all-MiniLM-L6-v2")

LATENCY_THRESHOLD_MS = 3000
MIN_OUTPUT_LENGTH = 5
DIM = 384
SIMILARITY_THRESHOLD = 0.75


class PipelineRequest(BaseModel):
    pipeline_name: str
    input: str


def detect_flags(output, status, latency_ms, error_message):
    flags = []
    if status == "error":
        flags.append("execution_error")
    if latency_ms is not None and latency_ms > LATENCY_THRESHOLD_MS:
        flags.append("high_latency")
    if status == "success" and (not output or len(output.strip()) < MIN_OUTPUT_LENGTH):
        flags.append("empty_or_short_output")
    if output and any(phrase in output.lower() for phrase in [
        "i don't know", "i cannot", "as an ai",
        "i'm not capable", "i'm not able", "i am not able",
        "i'm not designed", "not capable of", "unable to"
    ]):
        flags.append("low_confidence_response")
    return flags


def log_run(pipeline_name, input_text, output_text, status, latency_ms, error_message=None):
    flags = detect_flags(output_text, status, latency_ms, error_message)
    supabase.table("pipeline_runs").insert({
        "pipeline_name": pipeline_name,
        "input": input_text,
        "output": output_text,
        "status": status,
        "latency_ms": latency_ms,
        "error_message": error_message,
        "flags": flags
    }).execute()
    return flags


def find_similar_failures(input_text: str, top_k: int = 3):
    res = supabase.table("pipeline_runs").select("id, input, flags, status").execute()
    rows = res.data

    flagged = [r for r in rows if r.get("flags")]
    if not flagged:
        return []

    inputs = [r["input"] for r in flagged]
    embeddings = embedder.encode(inputs, normalize_embeddings=True).astype("float32")

    index = faiss.IndexFlatIP(DIM)
    index.add(embeddings)

    query_vec = embedder.encode([input_text], normalize_embeddings=True).astype("float32")
    D, I = index.search(query_vec, k=min(top_k, len(flagged)))

    results = []
    for score, idx in zip(D[0], I[0]):
        if score >= SIMILARITY_THRESHOLD:
            match = flagged[idx]
            results.append({
                "id": match["id"],
                "input": match["input"],
                "flags": match["flags"],
                "similarity": round(float(score), 3)
            })
    return results


@app.post("/run")
def run_pipeline(req: PipelineRequest):
    start = time.time()
    try:
        response = groq_client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=[{"role": "user", "content": req.input}]
        )
        output = response.choices[0].message.content
        latency_ms = int((time.time() - start) * 1000)
        flags = log_run(req.pipeline_name, req.input, output, "success", latency_ms)
        similar = find_similar_failures(req.input)
        return {"status": "success", "output": output, "latency_ms": latency_ms, "flags": flags, "similar_failures": similar}
    except Exception as e:
        latency_ms = int((time.time() - start) * 1000)
        flags = log_run(req.pipeline_name, req.input, None, "error", latency_ms, str(e))
        similar = find_similar_failures(req.input)
        return {"status": "error", "error": str(e), "latency_ms": latency_ms, "flags": flags, "similar_failures": similar}


@app.get("/logs")
def get_logs():
    res = supabase.table("pipeline_runs").select("*").order("created_at", desc=True).execute()
    return {"total": len(res.data), "logs": res.data}


@app.get("/flagged")
def get_flagged():
    res = supabase.table("pipeline_runs").select("*").order("created_at", desc=True).execute()
    flagged = [row for row in res.data if row.get("flags")]
    return {"total": len(flagged), "logs": flagged}


@app.post("/similar")
def similar_failures(req: PipelineRequest):
    results = find_similar_failures(req.input)
    return {"total": len(results), "similar_failures": results}