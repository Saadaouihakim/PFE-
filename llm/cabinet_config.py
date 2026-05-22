# -*- coding: utf-8 -*-
"""
cabinet_config.py — Configuration centrale du cabinet dentaire.

Source de vérité unique pour toutes les données métier du cabinet.
Règle : modifier UNIQUEMENT ce fichier pour adapter l'assistant
à un autre cabinet. Aucune donnée métier ne doit être codée en dur
ailleurs dans le projet.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List

logger = logging.getLogger(__name__)

# ═══════════════════════════════════════════════════════════════════════
# CONFIGURATION CABINET — adapter ces valeurs pour chaque déploiement
# ═══════════════════════════════════════════════════════════════════════

CABINET: Dict[str, Any] = {
    # Identité
    "nom_cabinet": "Cabinet Dentaire",
    "adresse_cabinet": "224 avenue du Prado, 13008 Marseille",
    "telephone_cabinet": "+33491776044",
    "email_cabinet": "contact@cabinetdentaire.fr",

    # Horaires
    "jours_ouverture": ["lundi", "mardi", "mercredi", "jeudi", "vendredi"],
    "horaires_ouverture": {"debut": 9, "fin": 18},
    "horaires_secretaire": {"debut": 9, "fin": 17},

    # Urgences
    "urgence_acceptation_externe": False,
    "urgence_garde": "09 705 00 205",
    "politique_douleur_interne": "J+0 ou J+1",

    # Services pratiqués
    "liste_specialites": [
        "implantologie", "orthodontie enfant", "orthodontie adulte",
        "parodontologie", "chirurgie parodontale",
        "prothèses amovibles", "prothèses fixes",
        "soins esthétiques", "blanchiment", "facettes dentaires",
        "détartrage", "contrôle", "scanner dentaire",
        "soins post-opératoires", "soins pour femmes enceintes",
    ],

    # Équipements
    "scanner_present": True,
    "acceptation_enfants_mineurs": True,

    # Politiques
    "politique_retard": "10 minutes",
    "politique_annulation": "24h de préavis",
    "plateforme_rdv": "Doctolib",
    "adresse_envoi_radios": "contact@cabinetdentaire.fr",
    "mode_paiement_acceptes": ["CB", "chèque", "espèces"],
}


# ═══════════════════════════════════════════════════════════════════════
# VALIDATION — exécutée au chargement du module
# ═══════════════════════════════════════════════════════════════════════

_REQUIRED_KEYS: List[str] = [
    "nom_cabinet", "adresse_cabinet", "telephone_cabinet",
    "horaires_ouverture", "urgence_garde", "liste_specialites",
]


def validate_cabinet(cfg: Dict[str, Any]) -> None:
    """Vérifie la présence des clés obligatoires au démarrage."""
    missing = [k for k in _REQUIRED_KEYS if k not in cfg]
    if missing:
        raise ValueError(f"[cabinet_config] Clés manquantes : {missing}")

    horaires = cfg.get("horaires_ouverture", {})
    if horaires.get("debut", 0) >= horaires.get("fin", 24):
        raise ValueError("[cabinet_config] Horaires d'ouverture incohérents.")


validate_cabinet(CABINET)


# ═══════════════════════════════════════════════════════════════════════
# CONTEXTE CONCIS POUR LE SYSTEM PROMPT
# ═══════════════════════════════════════════════════════════════════════

def build_context(cabinet: Dict[str, Any] | None = None) -> str:
    """
    Génère un bloc CONTEXTE CABINET court pour le system prompt.
    Volontairement concis : seulement les infos que le LLM ne peut pas
    déduire des scénarios RAG.
    """
    cab = cabinet or CABINET
    ho = cab["horaires_ouverture"]
    paiements = ", ".join(cab["mode_paiement_acceptes"])

    return (
        "CONTEXTE CABINET (ne pas lire au patient, référence interne) :\n"
        f"- {cab['nom_cabinet']}, {cab['adresse_cabinet']}\n"
        f"- Téléphone : {cab['telephone_cabinet']} · Email : {cab['email_cabinet']}\n"
        f"- Horaires : lun-ven {ho['debut']}h-{ho['fin']}h · Fermé week-end\n"
        f"- Urgence externe → garde dentaire : {cab['urgence_garde']}\n"
        f"- Paiements acceptés : {paiements}\n"
        f"- Annulation : préavis {cab['politique_annulation']} · Retard max : {cab['politique_retard']}"
    )
