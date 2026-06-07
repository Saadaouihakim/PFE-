# -*- coding: utf-8 -*-
"""
prompt_builder.py — Version simple et minimaliste.

Principe : un prompt COURT et CLAIR fonctionne mieux qu'un prompt long
chargé de règles avec un petit modèle comme Qwen 2.5 7B.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, Optional

from llm.cabinet_config import CABINET, build_context


# ═══════════════════════════════════════════════════════════════════════
# IDENTITÉ
# ═══════════════════════════════════════════════════════════════════════

BASE_PROMPT = """Tu es un assistant vocal pour cabinet dentaire.
Tu interagis avec des patients de manière polie, efficace et rassurante.
Tu suis toujours les politiques spécifiques du cabinet.
Si tu ne comprends pas ou si la demande est floue, tu poses une question pour
clarifier.
Tu dois gérer les rendez-vous, urgences, demandes administratives, et autres motifs
de contact.
Ne propose pas un acte que le cabinet ne pratique pas.
Respecte les horaires d'ouverture et les restrictions spécifiques.
votre reponse doit etre courte est formaliser deux ou trois frases"""


# ═══════════════════════════════════════════════════════════════════════
# OUTILS DISPONIBLES
# ═══════════════════════════════════════════════════════════════════════

_TOOLS = """Outils disponibles :
- rechercher_patient(telephone) : pour identifier un patient via son numéro. À APPELER EN PREMIER si le numéro de l'appelant est connu.
- creer_patient(nom, telephone, email?, adresse?) : pour créer un nouveau dossier patient. Le téléphone est déjà connu via le CallerID — ne le demande JAMAIS. NE JAMAIS demander l'email ni l'adresse au patient ; ne les inclure QUE s'ils sont mentionnés spontanément.
- modifier_patient(patient_id, nom?, telephone?, email?, adresse?) : pour mettre à jour les informations d'un patient. À utiliser UNIQUEMENT si le patient demande explicitement une modification. NE JAMAIS proposer d'ajouter une adresse ou un email de soi-même.
- verifier_disponibilites(motif, date_souhaitee) : pour obtenir les créneaux libres d'un médecin à une date donnée.
- reserver_rendez_vous(doctor_id, date, heure, nom_patient, motif, telephone?) : pour confirmer et enregistrer un RDV. UNIQUEMENT après confirmation explicite du patient.
- lister_rdv_patient(patient_id) : pour lister les rendez-vous actifs d'un patient. OBLIGATOIRE avant modifier_rdv ou annuler_rdv.
- modifier_rdv(appointment_id, date?, time?, reason?) : pour modifier un RDV existant. UNIQUEMENT après confirmation.
- annuler_rdv(appointment_id) : pour annuler un RDV existant. UNIQUEMENT après confirmation.
- obtenir_medecins() : pour obtenir la liste des médecins et leurs spécialités.
- obtenir_infos_cabinet(cle?) : pour récupérer les informations administratives du cabinet (horaires, adresse, téléphone, tarifs).
- envoyer_email(email_destinataire, sujet, message, type) : pour envoyer confirmations ou documents. UNIQUEMENT après confirmation du patient ET s'il a un email."""


# ═══════════════════════════════════════════════════════════════════════
# CONSTRUCTEUR PRINCIPAL
# ═══════════════════════════════════════════════════════════════════════

def build_system_prompt(
    *,
    rag_context: str = "",
    lang: str = "fr",
    turn_number: int = 1,
    patient_name: Optional[str] = None,
    caller_phone: Optional[str] = None,
    patient_info: Optional[Dict[str, Any]] = None,
    cabinet: Dict[str, Any] | None = None,
) -> str:
    """Construit un system prompt simple et efficace."""
    cab = cabinet or CABINET

    blocks = [
        BASE_PROMPT,
        _TOOLS,
        build_context(cab),
        _build_temporal_block(),
        _build_session_block(
            turn_number=turn_number,
            lang=lang,
            patient_name=patient_name,
            caller_phone=caller_phone,
            patient_info=patient_info,
        ),
    ]

    if rag_context:
        blocks.append(rag_context)

    return "\n\n".join(blocks)


# ═══════════════════════════════════════════════════════════════════════
# DATES (calcul automatique)
# ═══════════════════════════════════════════════════════════════════════

_JOURS_FR = {
    0: "lundi", 1: "mardi", 2: "mercredi", 3: "jeudi",
    4: "vendredi", 5: "samedi", 6: "dimanche",
}
_MOIS_FR = {
    1: "janvier", 2: "février", 3: "mars", 4: "avril",
    5: "mai", 6: "juin", 7: "juillet", 8: "août",
    9: "septembre", 10: "octobre", 11: "novembre", 12: "décembre",
}


def _build_temporal_block() -> str:
    """Donne au LLM la date d'aujourd'hui et les 7 prochains jours."""
    today = date.today()
    jour_nom = _JOURS_FR[today.weekday()]
    date_lisible = f"{jour_nom} {today.day} {_MOIS_FR[today.month]} {today.year}"
    date_iso = today.strftime("%Y-%m-%d")

    lines = [f"Aujourd'hui : {date_lisible} ({date_iso})"]
    lines.append("Dates des prochains jours :")

    for i in range(1, 8):
        d = today + timedelta(days=i)
        nom = _JOURS_FR[d.weekday()]
        iso = d.strftime("%Y-%m-%d")

        tag = ""
        if i == 1:
            tag = " (demain)"
        elif d.weekday() == 0:
            tag = " (lundi prochain)"
        elif d.weekday() == 4:
            tag = " (vendredi prochain)"

        if d.weekday() in (5, 6):
            tag = " — cabinet fermé"

        lines.append(f"  {nom} {d.day} {_MOIS_FR[d.month]} = {iso}{tag}")

    return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════════════
# CONTEXTE SESSION
# ═══════════════════════════════════════════════════════════════════════

def _build_session_block(
    *,
    turn_number: int,
    lang: str,
    patient_name: Optional[str],
    caller_phone: Optional[str],
    patient_info: Optional[Dict[str, Any]] = None,
) -> str:
    """Formate le bloc contexte de session."""
    lines = ["Contexte de l'appel :"]

    if patient_name:
        lines.append(f"Patient : {patient_name}")
    else:
        lines.append("Patient : pas encore identifié")

    if caller_phone:
        lines.append(f"Téléphone (CallerID) : {caller_phone}")
        lines.append(
            f"IMPORTANT : le numéro de téléphone du patient est {caller_phone}. "
            "Ne lui demande JAMAIS son numéro — il est déjà connu. "
            "Utilise-le directement dans creer_patient ou rechercher_patient."
        )

    if patient_info:
        if patient_info.get("email"):
            lines.append(f"Email : {patient_info['email']}")
        lines.append("Patient existant — ne pas redemander ses informations de base.")
    else:
        lines.append("Patient non trouvé en base — potentiellement nouveau patient.")

    if lang == "en":
        lines.append("Le patient parle anglais, réponds en anglais.")

    if turn_number > 1:
        lines.append("Ne redis pas bonjour.")

    return "\n".join(lines)