def llm_answer(question, hits, api_key, model="claude-sonnet-5-5"):
    """Optional generation step (bring your own API key). Falls back to extractive answers if unused."""
    from anthropic import Anthropic
    ctx = "\n\n".join(f"[{i + 1}] ({h['source']}) {h['text']}" for i, h in enumerate(hits))
    resp = Anthropic(api_key=api_key).messages.create(
        model=model, max_tokens=600,
        system="Answer ONLY from the provided context and cite sources like [1]. "
               "If the context does not contain the answer, say you don't know.",
        messages=[{"role": "user", "content": f"Context:\n{ctx}\n\nQuestion: {question}"}],
    )
    return resp.content[0].text
