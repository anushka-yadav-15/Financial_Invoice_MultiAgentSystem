"""
Standalone Microservice for CrewAI Verification Agent (A2A Protocol Server)
Exposed on port 8001 as specified in PRD Section 5.1 & 9.2.
"""

import os
import sys
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

WORKSPACE_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, WORKSPACE_ROOT)

from financial_invoice_mas.crewai_service.a2a_server import a2a_server

app = FastAPI(
    title="CrewAI A2A Verification Service",
    description="Cross-framework A2A Verification Server for Google ADK MAS",
    version="2.0.0"
)


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "CrewAI Verification Service",
        "protocol": "A2A/1.0",
        "framework": "CrewAI 1.15.33"
    }


@app.get("/agent-card.json")
def get_agent_card():
    """Returns the A2A Agent Card describing capabilities and schemas."""
    return a2a_server.handle_agent_card()


@app.post("/a2a/verify")
async def verify_discrepancy(request: Request):
    payload = await request.json()
    result = a2a_server.handle_verify_request(payload)
    return JSONResponse(content=result)


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8001, log_level="info")
