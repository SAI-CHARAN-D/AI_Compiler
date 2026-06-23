"""LLM Client module for the AI Compiler.

Provides a unified interface to Google Gemini via the new google-genai SDK.
Includes file-backed JSON caching (keyed by SHA-256 of prompt inputs) to
guarantee deterministic outputs on repeated runs and reduce API usage.
"""

import json
import os
import re
import time
import hashlib
from typing import Dict, Any, Tuple, Optional

from google import genai
from google.genai import types
from google.api_core.exceptions import ResourceExhausted

# ---------------------------------------------------------------------------
# Model configuration
# ---------------------------------------------------------------------------
MODEL_NAME = "models/gemini-2.5-flash-lite"   # lightweight non-thinking variant, ideal for JSON output

# ---------------------------------------------------------------------------
# Global retry counter (reset per prompt in run_eval)
# ---------------------------------------------------------------------------
_global_retries = 0


def get_and_reset_global_retries() -> int:
    global _global_retries
    val = _global_retries
    _global_retries = 0
    return val


# ---------------------------------------------------------------------------
# File-backed LLM cache
# ---------------------------------------------------------------------------
CACHE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "llm_cache.json")
_llm_cache: Dict[str, Any] = {}


def load_cache():
    global _llm_cache
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                _llm_cache = json.load(f)
        except Exception as e:
            print(f"[CACHE] Error loading cache: {e}")
            _llm_cache = {}


def save_cache():
    try:
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(_llm_cache, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[CACHE] Error saving cache: {e}")


load_cache()


# ---------------------------------------------------------------------------
# API key helper
# ---------------------------------------------------------------------------
def _ensure_api_key() -> Optional[str]:
    """Loads GEMINI_API_KEY from env or .env file."""
    if "GEMINI_API_KEY" not in os.environ:
        try:
            with open(".env", "r") as f:
                for line in f:
                    if "=" in line and not line.strip().startswith("#"):
                        key, val = line.strip().split("=", 1)
                        if key.strip() == "GEMINI_API_KEY":
                            os.environ["GEMINI_API_KEY"] = val.strip().strip('"').strip("'")
                            break
        except Exception:
            pass
    return os.environ.get("GEMINI_API_KEY")


# ---------------------------------------------------------------------------
# Response cleaning
# ---------------------------------------------------------------------------
def clean_json_response(text: str) -> str:
    """Strips markdown fences or extra spacing if the model outputs them."""
    cleaned = text.strip()
    match = re.search(r'```(?:json)?\s*(.*?)\s*```', cleaned, re.DOTALL | re.IGNORECASE)
    if match:
        cleaned = match.group(1).strip()
    return cleaned


# ---------------------------------------------------------------------------
# Rate-limit retry wrapper
# ---------------------------------------------------------------------------
def generate_with_retry(client, model_name, contents, config, max_attempts=5, delay_seconds=12):
    """Executes generate_content with retry loop for rate-limits and empty responses."""
    last_exc = None
    for attempt in range(max_attempts):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=contents,
                config=config,
            )
            # Guard against empty model output (blocked / safety filtered)
            raw = getattr(response, "text", None)
            if not raw or not raw.strip():
                print(f"[EMPTY RESPONSE] Model returned empty text. Retrying (attempt {attempt+1}/{max_attempts})...")
                time.sleep(3)
                continue
            return response
        except ResourceExhausted as e:
            last_exc = e
            print(f"[RATE LIMIT] ResourceExhausted. Sleeping {delay_seconds}s (attempt {attempt+1}/{max_attempts})...")
            time.sleep(delay_seconds)
        except Exception as e:
            last_exc = e
            err_str = str(e)
            if (
                "ResourceExhausted" in err_str
                or "429" in err_str
                or "exhausted" in err_str.lower()
                or "model output must contain" in err_str.lower()
                or "output text or tool calls" in err_str.lower()
            ):
                print(f"[RETRY] Transient error: {err_str[:120]}. Sleeping {delay_seconds}s (attempt {attempt+1}/{max_attempts})...")
                time.sleep(delay_seconds)
            else:
                raise
    # Final attempt — will raise if it fails again
    if last_exc:
        raise last_exc
    return client.models.generate_content(
        model=model_name,
        contents=contents,
        config=config,
    )


# ---------------------------------------------------------------------------
# Main JSON-structured call
# ---------------------------------------------------------------------------
def call_json(
    system_prompt: str,
    user_prompt: str,
    schema_hint: Optional[str] = None
) -> Tuple[Dict[str, Any], int, Dict[str, int]]:
    """Calls Google Gemini to get a structured JSON response.

    Uses a file-backed cache (SHA-256 key) so identical prompts always return
    the same output, guaranteeing pipeline determinism.

    Returns (parsed_dict, retries, token_counts).
    """
    api_key = _ensure_api_key()
    if not api_key:
        return (
            {"error": "GEMINI_API_KEY environment variable is missing."},
            0,
            {"input_tokens": 0, "output_tokens": 0},
        )

    # ------------------------------------------------------------------
    # Cache lookup
    # ------------------------------------------------------------------
    key_str = f"{system_prompt}|||{user_prompt}|||{schema_hint or ''}"
    key_hash = hashlib.sha256(key_str.encode("utf-8")).hexdigest()

    if key_hash in _llm_cache:
        entry = _llm_cache[key_hash]
        return entry["parsed_dict"], entry["retries"], entry["token_counts"]

    # ------------------------------------------------------------------
    # Build new-SDK client and generation config
    # ------------------------------------------------------------------
    client = genai.Client(api_key=api_key)

    full_system_prompt = system_prompt
    if schema_hint:
        full_system_prompt += f"\nYour response must conform to this schema:\n{schema_hint}"

    config = types.GenerateContentConfig(
        temperature=0.0,
        response_mime_type="application/json",
        system_instruction=full_system_prompt,
    )

    retries = 0
    total_input_tokens = 0
    total_output_tokens = 0

    def _do_call(prompt_text: str):
        nonlocal total_input_tokens, total_output_tokens
        response = generate_with_retry(client, MODEL_NAME, prompt_text, config)
        if hasattr(response, "usage_metadata") and response.usage_metadata:
            total_input_tokens += getattr(response.usage_metadata, "prompt_token_count", 0) or 0
            total_output_tokens += getattr(response.usage_metadata, "candidates_token_count", 0) or 0
        raw = getattr(response, "text", None)
        if not raw or not raw.strip():
            raise ValueError("Model returned an empty response (possibly safety-filtered).")
        return raw

    # ------------------------------------------------------------------
    # First attempt
    # ------------------------------------------------------------------
    try:
        raw_text = _do_call(user_prompt)
        parsed_dict = json.loads(clean_json_response(raw_text))

    except (json.JSONDecodeError, Exception) as first_err:
        # One structured retry with a stricter instruction
        retries = 1
        global _global_retries
        _global_retries += 1

        stricter_prompt = (
            f"{user_prompt}\n\n"
            "CRITICAL: Your previous response was invalid JSON. "
            "Return ONLY valid, parseable JSON with no markdown fences or extra text."
        )
        try:
            raw_text = _do_call(stricter_prompt)
            parsed_dict = json.loads(clean_json_response(raw_text))
        except Exception as retry_err:
            parsed_dict = {
                "error": "Failed to generate valid JSON from Gemini.",
                "details": str(retry_err),
                "original_exception": str(first_err),
            }

    # ------------------------------------------------------------------
    # Cache store
    # ------------------------------------------------------------------
    token_counts = {"input_tokens": total_input_tokens, "output_tokens": total_output_tokens}
    _llm_cache[key_hash] = {
        "parsed_dict": parsed_dict,
        "retries": retries,
        "token_counts": token_counts,
    }
    save_cache()

    return parsed_dict, retries, token_counts
