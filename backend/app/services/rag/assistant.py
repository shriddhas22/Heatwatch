"""Evidence-backed climate assistant with an optional LangChain generator."""
from __future__ import annotations

import os
import importlib.util
from typing import Any

from app.services.rag.generation import explain
from app.services.rag.retriever import Document, LocalRetriever


AUTHORITATIVE_DOCUMENTS = [
    Document(
        title="India Meteorological Department rainfall information",
        source_url="https://mausam.imd.gov.in/",
        text="The India Meteorological Department provides official weather observations, rainfall monitoring, forecasts, and climate services for India. Rainfall observations should be interpreted with their source period, units, and quality information.",
    ),
    Document(
        title="World Meteorological Organization climate services",
        source_url="https://wmo.int/activities/climate-services",
        text="Climate services turn climate data and information into products that support decisions. Historical anomalies describe departures from a reference period and do not by themselves establish impacts, drought declarations, or forecasts.",
    ),
    Document(
        title="IPCC climate change and water resources",
        source_url="https://www.ipcc.ch/report/ar6/wg2/chapter/chapter-4/",
        text="Climate risks to water resources depend on changing hazards, exposure, and vulnerability. Evidence should distinguish observed changes from attribution, projections, and local impacts.",
    ),
]

RETRIEVER = LocalRetriever(AUTHORITATIVE_DOCUMENTS)


def answer(question: str, assessment: dict[str, Any]) -> dict[str, Any]:
    passages = RETRIEVER.search(question)
    context = {"region_id": assessment.get("region_id") or "Maharashtra", "category": assessment.get("category") or "historical rainfall anomaly", "observation_date": assessment.get("observation_date") or "the selected period"}
    fallback = explain(context, passages)
    groq_key = os.getenv("GROQ_API_KEY")
    openai_key = os.getenv("OPENAI_API_KEY")
    api_key = groq_key or openai_key
    if not api_key or not passages:
        return {**fallback, "retrieved_documents": len(passages), "generator": "retrieval-grounded-fallback"}

    try:
        from langchain_core.prompts import ChatPromptTemplate
        from langchain_openai import ChatOpenAI

        context = "\n\n".join(f"{item['title']}: {item['text']}" for item in passages)
        prompt = ChatPromptTemplate.from_messages([
            ("system", "Answer only from the supplied climate sources. State uncertainty. Do not call an anomaly a drought or make a forecast. Keep the answer under 120 words."),
            ("human", "Question: {question}\nAssessment context: {assessment}\nSources:\n{context}"),
        ])
        model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b") if groq_key else os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        client_options: dict[str, Any] = {"model": model, "api_key": api_key, "temperature": 0}
        if groq_key:
            client_options["base_url"] = "https://api.groq.com/openai/v1"
        response = (prompt | ChatOpenAI(**client_options)).invoke({"question": question, "assessment": assessment, "context": context})
        generator = "groq-langchain" if groq_key else "langchain-openai"
        return {"text": response.content, "sources": [{"title": item["title"], "source_url": item["source_url"]} for item in passages], "generator": generator, "retrieved_documents": len(passages)}
    except (ImportError, RuntimeError, ValueError):
        return {**fallback, "retrieved_documents": len(passages), "generator": "retrieval-grounded-fallback"}


def provider_status() -> dict[str, Any]:
    groq_key = bool(os.getenv("GROQ_API_KEY"))
    openai_key = bool(os.getenv("OPENAI_API_KEY"))
    langchain_ready = bool(importlib.util.find_spec("langchain_core") and importlib.util.find_spec("langchain_openai"))
    return {"provider": "groq" if groq_key and langchain_ready else "openai" if openai_key and langchain_ready else "retrieval-fallback", "groq_configured": groq_key, "langchain_installed": langchain_ready, "documents_indexed": len(RETRIEVER.documents)}