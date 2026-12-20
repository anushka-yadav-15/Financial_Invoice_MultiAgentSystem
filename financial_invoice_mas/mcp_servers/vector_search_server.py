"""
Vector Search (RAG Knowledge Base) MCP Server
As specified in PRD Section 6.4 and FR-09, FR-23.
Retrieves vendor contract clauses, tax rules, and dispute precedents.
"""

import os
import json
from typing import Dict, Any, List
from mcp.server.mcpserver import MCPServer

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")


class KnowledgeBaseStore:
    def __init__(self):
        self.kb_items: List[Dict[str, Any]] = []
        self.load_data()

    def load_data(self):
        kb_path = os.path.join(DATA_DIR, "D5_knowledge_base.json")
        if os.path.exists(kb_path):
            with open(kb_path, "r", encoding="utf-8") as f:
                self.kb_items = json.load(f)

    def search(self, clause_type: str, vendor_id: str = "ALL", query: str = "") -> List[Dict[str, Any]]:
        results = []
        q_tokens = set(query.lower().split()) if query else set()

        for item in self.kb_items:
            # Match clause type if specified
            if clause_type and item.get("clause_type") != clause_type:
                continue

            # Match vendor_id or global ALL
            item_vend = item.get("vendor_id", "ALL")
            if vendor_id != "ALL" and item_vend not in ("ALL", vendor_id):
                continue

            text = item.get("text", "").lower()
            relevance = 1.0
            if q_tokens:
                matches = sum(1 for tok in q_tokens if tok in text)
                if matches == 0 and len(q_tokens) > 1:
                    continue
                relevance = matches / max(len(q_tokens), 1)

            results.append({
                "doc_id": item["doc_id"],
                "clause_type": item["clause_type"],
                "vendor_id": item["vendor_id"],
                "text": item["text"],
                "relevance_score": round(relevance, 2)
            })

        results.sort(key=lambda x: x["relevance_score"], reverse=True)
        return results[:3]


kb_store = KnowledgeBaseStore()
server = MCPServer("vector-search-mcp-server")


@server.tool()
def search_contract_clauses(vendor_id: str, query: str = "tolerance") -> Dict[str, Any]:
    """Retrieve contract price tolerance and payment clauses for a vendor."""
    hits = kb_store.search("PRICE_TOLERANCE", vendor_id=vendor_id, query=query)
    if not hits:
        hits = kb_store.search("PAYMENT_TERMS", vendor_id=vendor_id, query=query)
    return {"count": len(hits), "clauses": hits}


@server.tool()
def search_tax_rules(country: str, query: str = "standard rate") -> Dict[str, Any]:
    """Retrieve jurisdictional tax rules (GST, VAT, Sales Tax) for a country."""
    hits = kb_store.search("TAX_RULE", vendor_id="ALL", query=f"{country} {query}")
    return {"count": len(hits), "rules": hits}


@server.tool()
def search_precedents(query: str = "variance") -> Dict[str, Any]:
    """Retrieve historical dispute resolution precedents for reconciliation edge cases."""
    hits = kb_store.search("DISPUTE_PRECEDENT", vendor_id="ALL", query=query)
    return {"count": len(hits), "precedents": hits}

