# -*- coding: utf-8 -*-
"""

"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict, List

import requests

from llm.tools import TOOLS_DEFINITION, executer_tool

logger = logging.getLogger(__name__)

# ═══════════════════════════════════════════════════════════════════════
# CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════

OLLAMA_BASE: str = os.getenv("OLLAMA_BASE", "https://point-likely-parks-health.trycloudflare.com").rstrip("/")
OLLAMA_URL: str = f"{OLLAMA_BASE}/api/chat"
OLLAMA_TAGS_URL: str = f"{OLLAMA_BASE}/api/tags"
OLLAMA_MODEL: str = os.getenv("OLLAMA_MODEL", "Qwen2.5:14B")

MAX_TOOL_ITERATIONS: int = int(os.getenv("MAX_TOOL_ITERATIONS", "5"))
LLM_TIMEOUT: int = int(os.getenv("LLM_TIMEOUT", "120"))
TEMPERATURE: float = float(os.getenv("OLLAMA_TEMPERATURE", "0.3"))
NUM_PREDICT: int = int(os.getenv("OLLAMA_NUM_PREDICT", "1000"))
MAX_HISTORY_MESSAGES: int = int(os.getenv("MAX_HISTORY_MESSAGES", "10"))

_http = requests.Session()
_http.headers.update({"Content-Type": "application/json"})

# Messages d'erreur utilisateur
_ERR_CONNEXION = "Je suis désolé, une erreur technique est survenue. Veuillez réessayer."
_ERR_TIMEOUT = "Je mets un peu de temps à répondre. Pouvez-vous reformuler ?"
_ERR_FALLBACK = (
    "Je suis désolé, je n'ai pas pu traiter votre demande. "
    "Veuillez rappeler le cabinet."
)


# ═══════════════════════════════════════════════════════════════════════
# POINT D'ENTRÉE PRINCIPAL
# ═══════════════════════════════════════════════════════════════════════

def run(conversation: List[Dict[str, Any]], system_prompt: str) -> str:
    """
    Envoie la conversation au LLM et gère la boucle de function calling.

    La boucle :
      1. Envoie [system + history] au LLM
      2. Si le LLM demande un tool_call → l'exécute, injecte le résultat, rappelle le LLM
      3. Si le LLM produit du texte → c'est la réponse finale, on s
      0
      
      
      
      
      
      0
      ort
      4. Max MAX_TOOL_ITERATIONS pour éviter les boucles infinies
    """
    messages: List[Dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    messages.extend(_trim_history(conversation, MAX_HISTORY_MESSAGES))

    for iteration in range(MAX_TOOL_ITERATIONS):
        response_data = _call_ollama(messages)
        if response_data is None:
            return _ERR_CONNEXION

        message = response_data.get("message", {})
        content = (message.get("content") or "").strip()
        tool_calls = message.get("tool_calls") or []

        # Cas 1 : le LLM veut appeler un ou plusieurs outils
        if tool_calls:
            logger.info(
                "Itération %d — %d tool_call(s) demandé(s)",
                iteration + 1, len(tool_calls),
            )
            messages.append({
                "role": "assistant",
                "content": content,
                "tool_calls": tool_calls,
            })
            for tc in tool_calls:
                messages.append(_execute_tool_call(tc))
            continue

        # Cas 2 : réponse textuelle finale
        if content:
            logger.info("Réponse finale (iter=%d) : %s", iteration + 1, content[:120])
            return content

        # Cas 3 : réponse vide → on arrête
        logger.warning("Réponse vide du LLM à l'itération %d", iteration + 1)
        break

    logger.warning("Max iterations atteint (%d)", MAX_TOOL_ITERATIONS)
    return _ERR_FALLBACK


# ═══════════════════════════════════════════════════════════════════════
# APPEL HTTP OLLAMA
# ═══════════════════════════════════════════════════════════════════════

def _call_ollama(messages: List[Dict[str, Any]]) -> Dict[str, Any] | None:
    """Appelle l'API Ollama /api/chat. Retourne None en cas d'erreur."""
    payload = {
        "model": OLLAMA_MODEL,
        "messages": messages,
        "stream": False,
        "tools": TOOLS_DEFINITION,
        "options": {
            "temperature": TEMPERATURE,
            "num_predict": NUM_PREDICT,
        },
    }
    try:
        resp = _http.post(OLLAMA_URL, json=payload, timeout=LLM_TIMEOUT)
        resp.raise_for_status()
        return resp.json()
    except requests.exceptions.ConnectionError:
        logger.error("Ollama non accessible à %s", OLLAMA_URL)
    except requests.exceptions.Timeout:
        logger.error("Timeout Ollama après %ds", LLM_TIMEOUT)
    except requests.exceptions.HTTPError as exc:
        logger.error(
            "HTTP %s sur Ollama : %s",
            exc.response.status_code, exc.response.text[:200],
        )
    except Exception:
        logger.exception("Erreur inattendue Ollama")
    return None


# ═════                                                                                                        
# EXÉCUTION DES TOOLS
# ═══════════════════════════════════════════════════════════════════════

def _execute_tool_call(tc: Dict[str, Any]) -> Dict[str, str]:
    """Exécute un tool call et retourne le message de résultat."""
    function = tc.get("function") or {}
    tool_name = (function.get("name") or "").strip()
    raw_args = function.get("arguments", {})

    # Parser les arguments (str JSON ou dict)
    if isinstance(raw_args, str):
        try:
            args = json.loads(raw_args)
        except (json.JSONDecodeError, TypeError):
            logger.warning("Arguments invalides pour %s : %s", tool_name, raw_args[:100])
            args = {}
    elif isinstance(raw_args, dict):
        args = raw_args
    else:
        args = {}

    try:
        result = executer_tool(tool_name, args)
    except Exception:
        logger.exception("Erreur exécution tool %s", tool_name)
        result = json.dumps({"erreur": "Erreur lors de l'exécution de l'outil"})

    logger.info("Tool %s → %s", tool_name, str(result)[:120])

    return {
        "role": "tool",
        "content": str(result),
        "tool_call_id": tc.get("id", ""),
    }


# ═══════════════════════════════════════════════════════════════════════
# UTILITAIRES
# ═══════════════════════════════════════════════════════════════════════

def _trim_history(conversation: List[Dict[str, Any]], max_messages: int) -> List[Dict[str, Any]]:
    """Garde les N derniers messages pour limiter le contexte."""
    if max_messages <= 0:
        return []
    return list(conversation[-max_messages:])


# ═══════════════════════════════════════════════════════════════════════
# HEALTH CHECK
# ═══════════════════════════════════════════════════════════════════════

def check_available() -> bool:
    """Vérifie que le modèle est disponible sur Ollama."""
    try:
        resp = _http.get(OLLAMA_TAGS_URL, timeout=5)
        resp.raise_for_status()
        models = resp.json().get("models", [])
        found = any(OLLAMA_MODEL in (m.get("name") or "") for m in models)
        if found:
            logger.info("Modèle '%s' disponible sur Ollama", OLLAMA_MODEL)
        else:
            logger.warning("Modèle '%s' non trouvé sur Ollama", OLLAMA_MODEL)
        return found
    except Exception:
        logger.error("Ollama non accessible à %s", OLLAMA_TAGS_URL)
        return False
