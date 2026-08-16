"""
Policy Summariser
-----------------
Uses T5 (Text-to-Text Transfer Transformer) for abstractive summarization.
Stage 02 (Eval 2 — Transformer) as specified in Normify NLP design doc.
"""
import torch
from transformers import T5ForConditionalGeneration, T5Tokenizer

# Singleton for inference
_T5_MODEL = None
_T5_TOKENIZER = None

def _load_t5():
    global _T5_MODEL, _T5_TOKENIZER
    if _T5_MODEL is None:
        model_name = "t5-small"  # Using t5-small for efficiency
        _T5_TOKENIZER = T5Tokenizer.from_pretrained(model_name)
        _T5_MODEL = T5ForConditionalGeneration.from_pretrained(model_name)
    return _T5_MODEL, _T5_TOKENIZER

def t5_summarise(text: str, max_length: int = 150, min_length: int = 30) -> str:
    """Generate an abstractive summary using T5."""
    model, tokenizer = _load_t5()
    
    # Prepend the task prefix for T5
    input_text = "summarize: " + text
    
    inputs = tokenizer.encode(
        input_text, 
        return_tensors="pt", 
        max_length=512, 
        truncation=True
    )
    
    # Generate summary
    summary_ids = model.generate(
        inputs,
        max_length=max_length,
        min_length=min_length,
        length_penalty=2.0,
        num_beams=4,
        early_stopping=True
    )
    
    summary = tokenizer.decode(summary_ids[0], skip_special_tokens=True)
    return summary

def summarise(text: str, use_llm: bool = True, max_tokens: int = 150, n_sentences: int = 3) -> str:
    """
    Main summarisation entry point.
    Defaults to T5 (abstractive) if use_llm=True.
    """
    if use_llm:
        try:
            return t5_summarise(text, max_length=max_tokens)
        except Exception as e:
            print(f"[WARN] T5 Summarisation failed: {e}. Falling back to extractive.")
            return text[:200] + "..." # Naive fallback
    
    # Simple extractive fallback (first N sentences)
    import re
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    return " ".join(sentences[:n_sentences])
