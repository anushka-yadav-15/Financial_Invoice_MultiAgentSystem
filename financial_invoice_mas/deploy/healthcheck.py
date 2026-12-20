"""
Health Check Script for Financial MAS Deployed Services
As specified in PRD Section 8 NFR-13.
Validates responsiveness of Case Service, Verification Service (A2A), and MCP Tool Service.
"""

import sys
import urllib.request
import json


def check_endpoint(name: str, url: str) -> bool:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "HealthCheck/1.0"})
        with urllib.request.urlopen(req, timeout=5) as response:
            code = response.getcode()
            print(f"[{name}] {url} -> HTTP {code} (OK)")
            return code == 200
    except Exception as e:
        print(f"[{name}] {url} -> FAILED: {str(e)}")
        return False


def main():
    services = [
        ("Case Service (Local Streamlit)", "http://localhost:8501"),
        ("CrewAI A2A Server (Local Agent Card)", "http://localhost:8001/agent-card.json"),
        ("MCP Tool Service (Local Health)", "http://localhost:8002/health"),
        ("Public Cloudflare Demo UI", "https://trader-ground-illinois-advisors.trycloudflare.com")
    ]
    all_ok = True
    for name, url in services:
        if not check_endpoint(name, url):
            all_ok = False

    if all_ok:
        print("All deployed services healthy.")
        sys.exit(0)
    else:
        print("One or more services reported degradation.")
        sys.exit(1)


if __name__ == "__main__":
    main()

