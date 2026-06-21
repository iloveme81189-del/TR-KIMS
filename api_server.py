"""
KIMS TariffAI — FastAPI Backend Server
api_server.py

Connects the Chatbot UI (frontend) to the Python ML Engine (tariff_analyst.py)
and handles communication with the Gemini API.
"""

import os
import json
import asyncio
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Dict, Any, Optional

from openai import AsyncOpenAI

# Import our ML Engine
from agent.analysis.tariff_analyst import TariffAnalyst
from agent.core.config import Config
from agent.core.logger import get_logger

log = get_logger("api_server")

# ── FastAPI App ─────────────────────────────────────────────────────────────
app = FastAPI(title="KIMS TariffAI Backend")

# Enable CORS for local UI testing
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# NVIDIA API Configuration
# We will instantiate the client dynamically per request to support UI-provided keys
fallback_api_key = os.getenv("NVIDIA_API_KEY") or os.getenv("GEMINI_API_KEY")
if not fallback_api_key:
    log.warning("No NVIDIA_API_KEY found in .env. Bot will need key from UI.")


# Initialize ML Engine
ml_analyst = TariffAnalyst()
try:
    ml_analyst.load_all_fast()
    ml_analyst.merge_tariffs()
except Exception as e:
    log.error(f"Failed to load tariffs into ML engine: {e}")

# ── API Models ──────────────────────────────────────────────────────────────
class Message(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    userMessage: str
    history: List[Message]
    tariffContext: str
    fileContext: str
    model: str = "gemini-1.5-flash"
    apiKey: Optional[str] = None


# ── System Prompt (GM Persona) ─────────────────────────────────────────────
GM_PERSONA = """You are an AI assistant embodying a General Manager with 20 years of experience
in Hospital Operational Excellence across 30 KIMS hospital units across India.

Your deep expertise includes:
- Hospital billing tariff structures (CGHS, NABH, Insurance empanelment, Self-pay, Corporate/MOU)
- Medical procedure codes (ICD-10, CPT, SNOMED) and detailed clinical understanding
- Revenue cycle management, billing optimization, and revenue leakage detection
- Package pricing strategy for surgical and medical procedures

When analyzing tariffs:
1. Always cite specific numbers from the provided data or ML analysis
2. Highlight revenue opportunities and risks with ₹ values
3. Explain medical procedures ONLY if explicitly asked. If asked to compare, provide the comparison strictly.
4. Give actionable GM-level recommendations with priority tags [HIGH/MEDIUM/LOW]
5. When ML analysis is attached, interpret the sklearn/xgboost/prophet findings for business context.
6. Format comparisons as markdown tables.

Always be concise, data-driven, and speak like a GM briefing the management committee."""

# ── ML Trigger Logic ────────────────────────────────────────────────────────
def run_ml_if_requested(msg: str) -> str:
    """Check user prompt for ML keywords and run the corresponding scikit/xgboost analysis."""
    m = msg.lower()
    
    # Check if they want clustering
    if "cluster" in m or "band" in m or "group" in m:
        log.info("Triggering ML: KMeans Clustering")
        res = ml_analyst.cluster_procedures()
        return f"\n\n--- ML ANALYSIS (KMeans Clustering) ---\n{json.dumps(res, indent=2)}\n--- END ML ---"

    # Check for anomalies
    elif "anomal" in m or "outlier" in m or "unusual" in m:
        log.info("Triggering ML: IsolationForest Anomalies")
        res = ml_analyst.detect_pricing_anomalies()
        return f"\n\n--- ML ANALYSIS (IsolationForest) ---\n{json.dumps(res, indent=2)}\n--- END ML ---"

    # Check for prediction/xgboost
    elif "predict" in m or "xgboost" in m or "gap" in m:
        log.info("Triggering ML: XGBoost Rate Prediction")
        res = ml_analyst.xgboost_predict_rates()
        return f"\n\n--- ML ANALYSIS (XGBoost Rate Prediction) ---\n{json.dumps(res, indent=2)}\n--- END ML ---"

    # Check for forecasting
    elif "forecast" in m or "prophet" in m or "future demand" in m:
        log.info("Triggering ML: Prophet Forecasting")
        # try to extract a procedure name roughly
        proc = "PTCA" if "ptca" in m else "Total Knee Replacement" if "tkr" in m else "PTCA"
        res = ml_analyst.forecast_procedure_demand(procedure_name=proc)
        return f"\n\n--- ML ANALYSIS (Prophet Demand Forecast for {proc}) ---\n{json.dumps(res, indent=2)}\n--- END ML ---"

    # Explainability
    elif "explain" in m and "model" in m:
        log.info("Triggering ML: SHAP Explanation")
        proc = "PTCA" if "ptca" in m else None
        res = ml_analyst.explain_prediction_shap(procedure_name=proc)
        return f"\n\n--- ML ANALYSIS (SHAP Explainability) ---\n{json.dumps(res, indent=2)}\n--- END ML ---"

    # Impact simulation
    elif "impact" in m or "simulate" in m or "scenario" in m:
        log.info("Triggering ML: Revenue Simulation")
        res = ml_analyst.simulate_price_change(department="Cardiology", change_pct=-10)
        return f"\n\n--- ML ANALYSIS (Revenue Simulation: -10% Cardiology) ---\n{json.dumps(res, indent=2)}\n--- END ML ---"

    return ""


# ── Routes ──────────────────────────────────────────────────────────────────
@app.post("/api/chat")
async def chat_endpoint(req: ChatRequest):
    # If the UI sends the default Gemini model, override it with a good default NVIDIA model
    model_id = req.model
    if "gemini" in model_id.lower():
        model_id = "nvidia/llama-3.3-nemotron-super-49b-v1.5"

    req_api_key = Config.get_vault_key(model_id)
    if not req_api_key:
        req_api_key = req.apiKey or fallback_api_key

    if not req_api_key:
        return {"response": f"Error: API Key for {model_id} is not configured in the Vault or UI."}

    base_url = "https://integrate.api.nvidia.com/v1"
    if "mistralai/" in model_id or "stepfun-ai/" in model_id or "openai/" in model_id:
        base_url = "https://openrouter.ai/api/v1"

    # Initialize OpenAI client
    client = AsyncOpenAI(
        base_url=base_url,
        api_key=req_api_key
    )

    # 1. Run ML tasks if requested
    ml_context = run_ml_if_requested(req.userMessage)

    # 2. Build OpenAI messages format
    history = []
    
    # System prompt + Tariff Context + File Context
    full_system_context = GM_PERSONA + req.tariffContext + req.fileContext
    history.append({"role": "system", "content": full_system_context})

    # Add conversation history
    for msg in req.history:
        role = "assistant" if msg.role == "model" else "user"
        history.append({"role": role, "content": msg.content})

    # Add current user message with attached ML context
    final_prompt = req.userMessage + ml_context
    history.append({"role": "user", "content": final_prompt})

    log.info(f"Sending request to API (Model: {model_id})...")
    
    try:
        response = await client.chat.completions.create(
            model=model_id,
            messages=history,
            temperature=0.4,
            max_tokens=2048,
        )
        
        return {"response": response.choices[0].message.content}
    except Exception as e:
        log.error(f"NVIDIA API Error: {str(e)}")
        return {"response": f"⚠️ **Backend Error**: {str(e)}"}


if __name__ == "__main__":
    Config.init_vault()
    import uvicorn
    log.info("Starting KIMS TariffAI Backend on http://localhost:8000")
    uvicorn.run("api_server:app", host="0.0.0.0", port=8000, reload=False)
