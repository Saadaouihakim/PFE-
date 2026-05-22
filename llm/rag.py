# -*- coding: utf-8 -*-
"""
rag.py — RAG local : ChromaDB + e5-large directement sur la VM.
"""

from __future__ import annotations

import logging
import os
from typing import Any, Dict, List, Optional

from chromadb import PersistentClient
from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)

CHROMA_PATH : str = os.getenv("CHROMA_PATH", "/home/saadaoui/PFE/chroma_db/")
COLLECTION    : str   = os.getenv("CHROMA_COLLECTION",   "scenarios")
EMBED_MODEL   : str   = os.getenv("EMBED_MODEL",         "/home/saadaoui/PFE/models/multilingual-e5-large")
MIN_SIMILARITY: float = float(os.getenv("RAG_MIN_SIM",   "0.825"))
DEFAULT_TOP_K : int   = int(os.getenv("RAG_TOP_K",       "3"))

_is_ready_cache: bool = False
_col   = None
_model = None


def warm_up() -> None:
    global _col, _model, _is_ready_cache

    try:
        logger.info("Chargement modèle embeddings : %s ...", EMBED_MODEL)
        _model = SentenceTransformer(EMBED_MODEL)
        device = _model.device.type
        logger.info("✓ Modèle prêt sur %s", device)
    except Exception:
        logger.exception("Impossible de charger le modèle embeddings")
        return

    try:
        logger.info("Connexion ChromaDB local : %s ...", CHROMA_PATH)
        client = PersistentClient(path=CHROMA_PATH)
        _col   = client.get_collection(COLLECTION)
        logger.info("✓ ChromaDB OK — %d scénarios dans '%s'", _col.count(), COLLECTION)
        _is_ready_cache = True
    except Exception:
        logger.exception("Impossible d'ouvrir la collection ChromaDB")


def is_ready() -> bool:
    return _is_ready_cache


def _build_chain_context(scenario_id: str) -> str:
    chain, current, visited = [], scenario_id, set()
    for _ in range(6):
        if current in visited:
            break
        visited.add(current)
        res = _col.get(where={"scenario_id": current}, include=["metadatas"])
        if not res or not res.get("metadatas"):
            break
        meta = res["metadatas"][0]
        chain.insert(0, {
            "patient_dit": meta.get("patient_dit", ""),
            "ia_repond":   meta.get("ia_repond",   ""),
        })
        parent_raw = meta.get("parent_id", "")
        if not parent_raw or parent_raw.lower() in ("nan", "none", ""):
            break
        current = parent_raw.split(",")[0].strip()

    if len(chain) <= 1:
        return ""
    lines = ["Fil de conversation de référence :"]
    for step in chain:
        if step["patient_dit"]: lines.append(f"  Patient : {step['patient_dit']}")
        if step["ia_repond"]:   lines.append(f"  Aiden   : {step['ia_repond']}")
    return "\n".join(lines)


def retrieve(
    query: str,
    top_k: int = DEFAULT_TOP_K,
    history: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    if not _is_ready_cache or not query.strip():
        return []

    try:
        query_vec = _model.encode(
            ["query: " + query],
            normalize_embeddings=True
        ).tolist()

        res = _col.query(
            query_embeddings=query_vec,
            n_results=top_k * 2,
            include=["distances", "metadatas"]
        )

        results = []
        for dist, meta in zip(res["distances"][0], res["metadatas"][0]):
            sim = round(1 - dist, 3)

            if len(results) == 0 and sim < MIN_SIMILARITY:
                logger.info(
                    "RAG : similarité trop faible (%.3f < %.2f) pour '%s' → aucun contexte injecté",
                    sim, MIN_SIMILARITY, query[:60],
                )
                return []

            if sim < MIN_SIMILARITY:
                break

            results.append({
                "similarity":       sim,
                "scenario_id":      meta.get("scenario_id",      ""),
                "intent":           meta.get("intent",           ""),
                "cas_usage":        meta.get("cas_usage",        ""),
                "patient_dit":      meta.get("patient_dit",      ""),
                "ia_repond":        meta.get("ia_repond",        ""),
                "action_attendue":  meta.get("action_attendue",  ""),
                "remarques":        meta.get("remarques",        ""),
                "condition_metier": meta.get("condition_metier", ""),
                "step":             meta.get("step",             ""),
                "parent_id":        meta.get("parent_id",        ""),
                "chain_context":    _build_chain_context(meta.get("scenario_id", "")),
            })
            if len(results) >= top_k:
                break

        logger.info(
            "RAG query='%s' → %d résultats, top sim=%.3f",
            query[:60],
            len(results),
            results[0]["similarity"] if results else 0.0,
        )
        return results

    except Exception:
        logger.exception("Erreur lors de la recherche RAG locale")
        return []


def build_rag_context(
    query: str,
    top_k: int = DEFAULT_TOP_K,
    history: Optional[List[Dict[str, Any]]] = None,
) -> str:
    results = retrieve(query, top_k=top_k, history=history)
    if not results:
        return ""

    best   = results[0]
    others = results[1:]

    lines = []

    # ── Avertissement d'usage ──────────────────────────────────────
    lines.append(" Contexte RAG — EXEMPLES COMPLÉMENTAIRES UNIQUEMENT")
    lines.append(
        "Ces exemples sont fournis à titre indicatif pour t'aider à comprendre "
        "l'intention du patient. Tu dois raisonner par toi-même, adapter ta réponse "
        "au contexte réel de la conversation, et appeler les outils nécessaires. "
        "Ne jamais supposer qu'une action est faite sans avoir appelé le tool correspondant "
        "et reçu une confirmation explicite (succes=true)."
    )
    lines.append("")

    # ── Couche 1 : Intent détecté ──────────────────────────────────
    intent     = best.get("intent", "?")
    confidence = int(best.get("similarity", 0) * 100)
    lines.append(" Intent détecté")
    lines.append(f"{intent} — confiance {confidence}%")
    lines.append("")

    # ── Couche 2 : Action suggérée ────────────────────────────────
    action = best.get("action_attendue", "")
    if action:
        lines.append(" Action suggérée (à adapter selon le contexte réel)")
        lines.append(action)
        lines.append("")

    # ── Couche 3 : Exemple de réponse ─────────────────────────────
    lines.append(" Exemple de réponse (inspiration uniquement, ne pas copier)")

    chain_context = best.get("chain_context", "")
    if chain_context:
        lines.append(chain_context)
        lines.append(f"→ Exemple : \"{best.get('ia_repond', '')}\"")
    else:
        patient_dit = best.get("patient_dit", "")
        ia_repond   = best.get("ia_repond", "")
        if patient_dit:
            lines.append(f"Patient a dit : \"{patient_dit}\"")
        if ia_repond:
            lines.append(f"Exemple réponse : \"{ia_repond}\"")

    cas_usage = best.get("cas_usage", "")
    if cas_usage:
        lines.append(f"Cas           : {cas_usage}")

    step = best.get("step", "")
    if step:
        lines.append(f"Étape         : {step}")

    lines.append("")

    # ── Couche 4 : Alternatives proches ───────────────────────────
    close = [r for r in others if r.get("similarity", 0) > 0.70]
    if close:
        lines.append(" Autres exemples proches")
        for r in close[:2]:
            sim    = int(r.get("similarity", 0) * 100)
            intent = r.get("intent", "?")
            repond = (r.get("ia_repond") or "")[:60]
            lines.append(f"- {intent} ({sim}%) : \"{repond}...\"")
        lines.append("")

    logger.info(
        "[RAG] %-35s | cas=%-25s | sim=%.2f | action=%s",
        best.get("intent", ""),
        best.get("cas_usage", ""),
        best.get("similarity", 0),
        best.get("action_attendue", ""),
    )
    return "\n".join(lines)