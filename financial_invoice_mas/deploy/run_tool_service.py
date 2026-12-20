"""
Standalone Microservice for Five MCP Tool Servers
Exposed on port 8002 as specified in PRD Section 5.1, 6.4, & 9.2.
"""

import os
import sys
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

WORKSPACE_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, WORKSPACE_ROOT)

from financial_invoice_mas.mcp_servers.mcp_client import MCPClientProxy

app = FastAPI(
    title="Five MCP Tool Service",
    description="Tool Service hosting ERP, Vector RAG, Document Parser, Calculator, and Risk Model MCP tools",
    version="2.0.0"
)


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "Five MCP Tool Servers",
        "servers": [
            "erp_lookup_server",
            "vector_search_server",
            "document_parser_server",
            "calculator_server",
            "risk_model_server"
        ],
        "tool_count": len(MCPClientProxy.TOOL_ROUTING)
    }


@app.post("/mcp/call/{tool_name}")
async def call_mcp_tool(tool_name: str, request: Request):
    body = await request.json()
    agent_name = body.get("agent_name", "reconciliation_agent")
    arguments = body.get("arguments", {})
    trace_id = body.get("trace_id")

    try:
        res = MCPClientProxy.call_tool(agent_name, tool_name, arguments, trace_id=trace_id)
        return {"success": True, "result": res}
    except Exception as e:
        return JSONResponse(status_code=400, content={"success": False, "error": str(e)})


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8002, log_level="info")
