from typing import Tuple
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from services.extraction import get_llm
from services.quota import DegradationTier, quota_manager


def _extractive_fallback(context: str, reason: str) -> str:
    """L4 Extractive Mode: return grounded context snippets with 0 LLM calls."""
    if not context or not context.strip():
        return "I don't have enough information to answer that based on the provided documents."
    lines = [line.strip() for line in context.splitlines() if line.strip()]
    snippet = "\n".join(lines[:8])
    return f"[Extractive Mode — {reason}]\n\n{snippet}"


def verify_groundedness(answer: str, context: str) -> bool:
    """Deterministic check that the answer is non-empty and not a generic error."""
    if not answer or not answer.strip():
        return False
    if answer.startswith("Sorry, I encountered an error"):
        return False
    return True


def generate_answer(query: str, context: str) -> Tuple[str, int, str]:
    """
    Generates a natural language answer based ONLY on the provided context,
    enforcing quota reservation, circuit breaking, and L4 extractive fallback.
    Returns (answer, tokens_used, degradation_tier).
    """
    tier = quota_manager.current_tier()
    if tier == DegradationTier.L4:
        return _extractive_fallback(context, "quota exhausted or circuit open"), 0, tier.value

    est_tokens = max(256, (len(query) + len(context)) // 4 + 300)
    reservation = quota_manager.reserve(est_tokens)
    if not reservation.granted:
        return _extractive_fallback(context, "rate limit reached"), 0, DegradationTier.L4.value

    llm = get_llm()
    
    system_prompt = """You are a helpful, expert knowledge assistant. 
Your task is to answer the user's question based strictly on the provided context.

The context contains two types of information:
1. Semantic Context: Direct quotes from the source documents.
2. Relational Context: Structural facts from the Knowledge Graph.

CRITICAL RULES:
- Use ONLY the provided context to answer the question. Do not use outside knowledge.
- If the context does not contain enough information to answer the question, clearly state: "I don't have enough information to answer that based on the provided documents."
- Synthesize the semantic and relational context smoothly into a natural, easy-to-read response.
- Do not mention "semantic context" or "relational context" in your answer. Just answer the question directly.

CONTEXT:
{context}
"""

    prompt = ChatPromptTemplate.from_messages([
        ("system", system_prompt),
        ("human", "{question}")
    ])
    
    chain = prompt | llm | StrOutputParser()
    
    try:
        response = chain.invoke({
            "context": context,
            "question": query
        })
        actual_tokens = max(1, (len(query) + len(context) + len(response)) // 4)
        quota_manager.reconcile(reservation, actual_tokens)
        quota_manager.circuit_breaker.record_success()
        return response, actual_tokens, tier.value
    except Exception as e:
        quota_manager.reconcile(reservation, 0)
        quota_manager.circuit_breaker.record_failure()
        print(f"Error during generation: {e}")
        return _extractive_fallback(context, "upstream LLM error"), 0, DegradationTier.L4.value
