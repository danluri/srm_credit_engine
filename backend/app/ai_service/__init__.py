"""Flask microservice that hosts LangChain-backed endpoints.

The FastAPI monolith proxies to this service under ``/api/v1/ai/*`` so the
LangChain / LLM dependency surface stays isolated from the business core.
"""
