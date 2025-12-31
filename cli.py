#!/usr/bin/env python3
"""
Simple CLI for CUGA CRM Agent.
Uses the CUGA backend API to send queries and get responses via SSE stream.
"""
import requests
import sys
import json
import os

CUGA_URL = os.getenv("CUGA_URL", "http://localhost:7860")

def chat(query: str) -> str:
    """Send a query to CUGA via SSE stream and collect the response."""
    try:
        # Use the CUGA stream endpoint with SSE
        response = requests.post(
            f"{CUGA_URL}/stream",
            json={"query": query},
            headers={"Content-Type": "application/json"},
            stream=True,
            timeout=120
        )
        response.raise_for_status()
        
        # Parse SSE events and get the final answer
        final_answer = None
        for line in response.iter_lines():
            if line:
                line = line.decode('utf-8')
                if line.startswith('data:'):
                    data = line[5:].strip()
                    if data:
                        try:
                            event = json.loads(data)
                            # Look for Answer event with "data" field
                            if "data" in event and isinstance(event["data"], str):
                                final_answer = event["data"]
                            elif "final_answer" in event:
                                final_answer = event["final_answer"]
                        except json.JSONDecodeError:
                            pass
        
        return final_answer if final_answer else "No response received"
    except requests.exceptions.ConnectionError:
        return f"Error: Cannot connect to CUGA at {CUGA_URL}. Is it running?"
    except Exception as e:
        return f"Error: {e}"

def main():
    if len(sys.argv) > 1:
        # One-shot mode: pass query as argument
        query = " ".join(sys.argv[1:])
        print(chat(query))
    else:
        # Interactive mode
        print("CUGA CRM CLI (type 'exit' to quit)")
        print("-" * 40)
        while True:
            try:
                query = input("\n🔹 You: ").strip()
                if query.lower() in ("exit", "quit", "q"):
                    print("Goodbye!")
                    break
                if not query:
                    continue
                print("\n🤖 CUGA:", chat(query))
            except KeyboardInterrupt:
                print("\nGoodbye!")
                break

if __name__ == "__main__":
    main()
