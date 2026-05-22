# -*- coding: utf-8 -*-
"""
conversation_manager.py
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from llm.api_client import find_patient_by_phone
from llm.ollama_client import check_available, run as llm_run
from llm.prompt_builder import build_system_prompt
from llm.rag import build_rag_context, is_ready as rag_is_ready, warm_up as rag_warm_up

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════
# SESSION D'APPEL
# ═══════════════════════════════════════════════════════════════════════

@dataclass
class CallSession:
    """État d'un appel téléphonique en cours."""

    call_id: str
    start_time: float = field(default_factory=time.time)
    conversation: List[Dict[str, str]] = field(default_factory=list)
    patient_name: Optional[str] = None
    caller_phone: Optional[str] = None
    patient_info: Optional[Dict[str, Any]] = None
    lang: str = "fr"

    @property
    def duration(self) -> float:
        return time.time() - self.start_time

    @property
    def turn_count(self) -> int:
        return sum(1 for m in self.conversation if m.get("role") == "user")


# ═══════════════════════════════════════════════════════════════════════
# CONVERSATION MANAGER
# ═══════════════════════════════════════════════════════════════════════

class ConversationManager:
    """Orchestrateur principal des conversations patient-assistant."""

    def __init__(self) -> None:
        if not rag_is_ready():
            logger.info("Vérification du service RAG...")
            rag_warm_up()

        if check_available():
            logger.info("ConversationManager prêt")
        else:
            logger.warning("Ollama non disponible au démarrage")

    # ─────────────────────────────────────────────────────────────────
    # CYCLE DE VIE
    # ─────────────────────────────────────────────────────────────────

    def start_call(self, call_id: str, caller_phone: str = "") -> CallSession:
        """Démarre un appel et retourne la session initialisée."""
        session = CallSession(call_id=call_id, caller_phone=caller_phone)

        greeting = "Bonjour, comment puis-je vous aider ?"
        if caller_phone:
            logger.info("Recherche patient pour numéro : '%s'", caller_phone)
            patient = find_patient_by_phone(caller_phone)
            logger.info("Résultat API patient : %s", patient)
            if patient and patient.get("name"):
                session.patient_name = patient["name"]
                session.patient_info = patient
                greeting = f"Bonjour {session.patient_name}, comment puis-je vous aider ?"

        session.conversation.append({"role": "assistant", "content": greeting})
        logger.info(
            "Appel démarré — id=%s phone=%s patient=%s",
            call_id, caller_phone or "-", session.patient_name or "inconnu",
        )
        return session

    def process_turn(self, session: CallSession, text: str) -> str:
        """Traite un tour de conversation et retourne la réponse."""
        text = (text or "").strip()
        if not text:
            return "Je n'ai pas bien entendu. Pouvez-vous répéter ?"

        logger.info("[Tour %d] Patient : %s", session.turn_count + 1, text[:140])

        # 1. Détection rapide de la langue
        session.lang = "en" if self._is_english(text) else "fr"

        # 2. Extraction nom patient si pas encore connu
        self._try_extract_patient_name(session, text)

        # 3. Ajout du message patient à l'historique
        session.conversation.append({"role": "user", "content": text})

        # 4. Récupération RAG
        rag_context = build_rag_context(
            text,
            top_k=3,
            history=session.conversation,
        )

        # 5. Construction du prompt
        system_prompt = build_system_prompt(
            rag_context=rag_context,
            lang=session.lang,
            turn_number=session.turn_count,
            patient_info=session.patient_info,
            caller_phone=session.caller_phone,   # ← AJOUT : injecte le CallerID
        )
        """logger.info("--- context  %s", rag_context)"""

        # 6. Appel du LLM
        response = llm_run(
            conversation=session.conversation,
            system_prompt=system_prompt,
        )

        # 7. Enregistrement de la réponse
        session.conversation.append({"role": "assistant", "content": response})
        logger.info("[Tour %d] Assistant : %s", session.turn_count, response[:140])
        return response

    def end_call(self, session: CallSession) -> None:
        """Termine l'appel et log le résumé."""
        logger.info(
            "Fin appel — id=%s durée=%.1fs tours=%d",
            session.call_id, session.duration, session.turn_count,
        )

    # ─────────────────────────────────────────────────────────────────
    # UTILITAIRES
    # ─────────────────────────────────────────────────────────────────

    @staticmethod
    def _try_extract_patient_name(session: CallSession, text: str) -> None:
        """Tente d'extraire le nom du patient depuis le texte."""
        if session.patient_name:
            return

        pattern = (
            r"(?:je suis|je m['\u2019]appelle|mon nom est|c['\u2019]est)"
            r"\s+([A-ZÀ-Ÿa-zà-ÿ]{2,}(?:\s+[A-ZÀ-Ÿa-zà-ÿ]{2,})?)"
        )
        m = re.search(pattern, text, re.IGNORECASE)
        if not m:
            return

        stop = {"une", "le", "la", "les", "un", "des", "mon", "ma", "pas", "sais", "euh"}
        words = [w for w in m.group(1).split() if w.lower() not in stop and len(w) >= 2]
        if words:
            session.patient_name = " ".join(w.capitalize() for w in words)
            logger.info("Nom patient extrait : %s", session.patient_name)

    @staticmethod
    def _is_english(text: str) -> bool:
        """Détecte si le texte est en anglais (heuristique simple)."""
        markers = (
            r"\bhello\b", r"\bhi\b", r"\bplease\b", r"\bappointment\b",
            r"\benglish\b", r"\bcheck-up\b", r"\bdentist\b",
        )
        lower = text.lower()
        return any(re.search(p, lower) for p in markers)