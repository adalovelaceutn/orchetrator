"""
Factory del LLM usando Hugging Face Inference API.
Retorna una instancia de ChatHuggingFace lista para usar en LangChain/LangGraph.
Las credenciales y la URL se leen desde .env a través de `settings`.
"""
from __future__ import annotations

from functools import lru_cache

from langchain_huggingface import ChatHuggingFace, HuggingFaceEndpoint

from app.infrastructure.config import settings


@lru_cache(maxsize=1)
def get_llm() -> ChatHuggingFace:
    """
    Instancia singleton del LLM.
    Usa HuggingFaceEndpoint (Inference API serverless o endpoint dedicado)
    y lo envuelve en ChatHuggingFace para compatibilidad con el protocolo
    de mensajes de LangChain (HumanMessage / AIMessage).
    """
    endpoint = HuggingFaceEndpoint(
        endpoint_url=settings.HF_INFERENCE_URL,
        huggingfacehub_api_token=settings.HF_API_KEY,
        task="text-generation",
        max_new_tokens=1024,
        temperature=0.3,
        do_sample=True,
    )
    return ChatHuggingFace(llm=endpoint)
