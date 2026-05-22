# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import logging
from datetime import date as date_cls, timedelta
from typing import Any, Dict, List

from llm.api_client import (
    Creneau,
    create_patient,
    doctor_id_pour_motif,
    envoyer_email,
    find_patient_by_phone,
    get_disponibilites,
    get_doctor_name,
    get_doctors,
    reserver_rdv,
    update_patient,
)

logger = logging.getLogger(__name__)

TOOLS_DEFINITION: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "verifier_disponibilites",
            "description": (
                "Vérifie les créneaux disponibles pour un médecin à une date donnée. "
                "À appeler quand le patient demande un rendez-vous et qu'on connaît "
                "le motif et la date souhaitée. Convertis les dates relatives "
                "(demain, ce lundi, semaine prochaine) en format YYYY-MM-DD."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "motif": {
                        "type": "string",
                        "description": (
                            "Motif de la consultation (détartrage, implant, "
                            "orthodontie, contrôle, urgence, etc.)"
                        ),
                    },
                    "date_souhaitee": {
                        "type": "string",
                        "description": "Date au format YYYY-MM-DD.",
                    },
                },
                "required": ["motif", "date_souhaitee"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "reserver_rendez_vous",
            "description": (
                "Réserve un rendez-vous dans Google Calendar. "
                "À appeler UNIQUEMENT après confirmation explicite du patient "
                "ET après avoir identifié le patient (rechercher_patient ou creer_patient)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "doctor_id": {
                        "type": "integer",
                        "description": "ID du médecin (obtenu via verifier_disponibilites).",
                    },
                    "date": {
                        "type": "string",
                        "description": "Date au format YYYY-MM-DD.",
                    },
                    "heure": {
                        "type": "string",
                        "description": "Heure au format HH:MM:SS (ex: 09:00:00).",
                    },
                    "nom_patient": {
                        "type": "string",
                        "description": "Nom complet du patient.",
                    },
                    "motif": {
                        "type": "string",
                        "description": "Motif de la consultation.",
                    },
                    "telephone": {
                        "type": "string",
                        "description": "Numéro de téléphone du patient (optionnel).",
                    },
                },
                "required": ["doctor_id", "date", "heure", "nom_patient", "motif"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "obtenir_medecins",
            "description": "Retourne la liste des médecins du cabinet avec leurs spécialités.",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "rechercher_patient",
            "description": (
                "Recherche un patient existant dans la base par son numéro "
                "de téléphone. À APPELER EN PREMIER dès le début de l'appel si "
                "on a le numéro de l'appelant, pour savoir si le patient est déjà "
                "connu. Si 'trouve' est false, appeler ensuite creer_patient après "
                "avoir demandé le nom."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "telephone": {
                        "type": "string",
                        "description": "Numéro de téléphone du patient.",
                    },
                },
                "required": ["telephone"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "creer_patient",
            "description": (
                "Crée un nouveau patient dans la base du cabinet. À appeler "
                "UNIQUEMENT quand rechercher_patient a retourné trouve=false "
                "et qu'on a obtenu le nom complet du patient."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "nom": {
                        "type": "string",
                        "description": "Nom complet du patient (prénom + nom).",
                    },
                    "telephone": {
                        "type": "string",
                        "description": "Numéro de téléphone du patient.",
                    },
                    "email": {
                        "type": "string",
                        "description": "Adresse email du patient (optionnel).",
                    },
                },
                "required": ["nom", "telephone"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "modifier_patient",
            "description": (
                "Met à jour les informations d'un patient existant "
                "(email, téléphone, nom). Ne fournir QUE les champs à modifier."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "patient_id": {
                        "type": "integer",
                        "description": "ID du patient (obtenu via rechercher_patient).",
                    },
                    "nom": {
                        "type": "string",
                        "description": "Nouveau nom complet (optionnel).",
                    },
                    "telephone": {
                        "type": "string",
                        "description": "Nouveau numéro de téléphone (optionnel).",
                    },
                    "email": {
                        "type": "string",
                        "description": "Nouvelle adresse email (optionnel).",
                    },
                },
                "required": ["patient_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "envoyer_email",
            "description": (
                "Envoie un email au patient. À utiliser uniquement après confirmation "
                "explicite du patient ET si on a son email."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "email_destinataire": {
                        "type": "string",
                        "description": "Adresse email du patient.",
                    },
                    "sujet": {
                        "type": "string",
                        "description": "Sujet de l'email.",
                    },
                    "message": {
                        "type": "string",
                        "description": "Corps du message en français.",
                    },
                    "type": {
                        "type": "string",
                        "enum": ["confirmation_rdv", "reponse_question", "info_generale"],
                        "description": "Type d'email.",
                    },
                },
                "required": ["email_destinataire", "sujet", "message", "type"],
            },
        },
    },
]


# ═══════════════════════════════════════════════════════════════════════
# DISPATCHER
# ═══════════════════════════════════════════════════════════════════════

_TOOL_REGISTRY: Dict[str, Any] = {}


def _register(name: str):
    def decorator(func):
        _TOOL_REGISTRY[name] = func
        return func
    return decorator


def executer_tool(tool_name: str, tool_args: Dict[str, Any]) -> str:
    logger.info("Tool appelé : %s(%s)", tool_name, tool_args)
    handler = _TOOL_REGISTRY.get(tool_name)
    if handler is None:
        return json.dumps({"erreur": f"Tool inconnu : {tool_name}"})
    try:
        return handler(**tool_args)
    except Exception:
        logger.exception("Erreur exécution tool %s", tool_name)
        return json.dumps({"erreur": f"Erreur interne lors de l'exécution de {tool_name}"})


# ═══════════════════════════════════════════════════════════════════════
# HANDLERS : AGENDA
# ═══════════════════════════════════════════════════════════════════════

@_register("verifier_disponibilites")
def _verifier_disponibilites(
    motif: str,
    date_souhaitee: str = None,
    date: str = None,
    **_,
) -> str:
    try:
        # Accepte 'date_souhaitee' (nom officiel) ET 'date' (alias envoyé par le LLM)
        date_str = date_souhaitee or date
        if not date_str:
            return json.dumps({"erreur": "Paramètre date manquant"})

        doctor_id   = doctor_id_pour_motif(motif)
        doctor_name = get_doctor_name(doctor_id) or f"Dr #{doctor_id}"
        date_obj    = date_cls.fromisoformat(date_str)  # date_cls = datetime.date

        creneaux = get_disponibilites(doctor_id, date_obj, max_creneaux=3)

        if not creneaux:
            creneaux = get_disponibilites(
                doctor_id, date_obj + timedelta(days=1), max_creneaux=3,
            )

        if not creneaux:
            return json.dumps({
                "disponibilites": [],
                "medecin":        doctor_name,
                "message":        "Aucune disponibilité dans les prochains jours",
            })

        return json.dumps({
            "disponibilites": [
                {
                    "numero":    i + 1,
                    "heure":     c.heure,
                    "date":      c.date_str,
                    "label":     str(c),
                    "doctor_id": doctor_id,
                }
                for i, c in enumerate(creneaux)
            ],
            "medecin":   doctor_name,
            "doctor_id": doctor_id,
        })

    except Exception as exc:
        logger.exception("Erreur verifier_disponibilites : %s", exc)
        return json.dumps({"erreur": str(exc)})


@_register("reserver_rendez_vous")
def _reserver_rendez_vous(
    doctor_id: int,
    date: str,
    heure: str,
    nom_patient: str,
    motif: str,
    telephone: str = "",
    **_,
) -> str:
    try:
        creneau = Creneau(
            heure=heure,
            doctor_id=doctor_id,
            doctor_name=get_doctor_name(doctor_id) or f"Dr #{doctor_id}",
            date_str=date,
        )
        rdv = reserver_rdv(
            creneau=creneau,
            patient_nom=nom_patient,
            motif=motif,
            telephone=telephone or None,
        )
        if rdv:
            return json.dumps({
                "succes":          True,
                "confirmation":    rdv.resume(),
                "google_event_id": rdv.google_event_id,
                "date_heure":      rdv.date_heure_str(),
                "medecin":         rdv.doctor_name,
            })
        return json.dumps({
            "succes":  False,
            "message": "Échec création RDV — créneau peut-être déjà pris",
        })
    except Exception as exc:
        logger.exception("Erreur reserver_rendez_vous : %s", exc)
        return json.dumps({"succes": False, "erreur": str(exc)})


# ═══════════════════════════════════════════════════════════════════════
# HANDLERS : MÉDECINS
# ═══════════════════════════════════════════════════════════════════════

@_register("obtenir_medecins")
def _obtenir_medecins(**_) -> str:
    try:
        doctors = get_doctors()
        return json.dumps({
            "medecins": [
                {
                    "id":         d["id"],
                    "nom":        d["name"],
                    "specialite": d.get("specialty", "généraliste"),
                }
                for d in doctors
            ]
        })
    except Exception as exc:
        return json.dumps({"erreur": str(exc)})


# ═══════════════════════════════════════════════════════════════════════
# HANDLERS : PATIENTS
# ═══════════════════════════════════════════════════════════════════════

@_register("rechercher_patient")
def _rechercher_patient(telephone: str, **_) -> str:
    try:
        patient = find_patient_by_phone(telephone)
        if patient:
            return json.dumps({
                "trouve":    True,
                "patient_id": patient.get("id"),
                "nom":        patient.get("name", ""),
                "email":      patient.get("email", ""),
                "telephone":  patient.get("phone", ""),
            })
        return json.dumps({"trouve": False})
    except Exception as exc:
        logger.exception("Erreur rechercher_patient")
        return json.dumps({"erreur": str(exc)})


@_register("creer_patient")
def _creer_patient(nom: str, telephone: str, email: str = "", **_) -> str:
    try:
        patient = create_patient(name=nom, phone=telephone, email=email or None)
        if patient:
            return json.dumps({
                "succes":     True,
                "patient_id": patient.get("id"),
                "nom":        nom,
                "message":    f"Patient {nom} créé avec succès",
            })
        return json.dumps({"succes": False, "erreur": "Impossible de créer le patient"})
    except Exception as exc:
        logger.exception("Erreur creer_patient")
        return json.dumps({"succes": False, "erreur": str(exc)})


@_register("modifier_patient")
def _modifier_patient(
    patient_id: int,
    nom: str = None,
    telephone: str = None,
    email: str = None,
    **_,
) -> str:
    try:
        patient = update_patient(patient_id=patient_id, name=nom, phone=telephone, email=email)
        if patient:
            return json.dumps({
                "succes":     True,
                "patient_id": patient_id,
                "message":    "Informations mises à jour",
            })
        return json.dumps({"succes": False, "erreur": "Patient introuvable ou aucun champ à modifier"})
    except Exception as exc:
        logger.exception("Erreur modifier_patient")
        return json.dumps({"succes": False, "erreur": str(exc)})


# ═══════════════════════════════════════════════════════════════════════
# HANDLERS : COMMUNICATION
# ═══════════════════════════════════════════════════════════════════════

@_register("envoyer_email")
def _envoyer_email(
    email_destinataire: str,
    sujet: str,
    message: str,
    type: str = "info_generale",
    **_,
) -> str:
    try:
        if not email_destinataire or "@" not in email_destinataire:
            return json.dumps({"succes": False, "erreur": "Adresse email invalide"})
        result = envoyer_email(
            destinataire=email_destinataire,
            sujet=sujet,
            message=message,
            type_email=type,
        )
        if result and result.get("success"):
            return json.dumps({"succes": True, "message": f"Email envoyé à {email_destinataire}"})
        return json.dumps({"succes": False, "erreur": "Échec de l'envoi de l'email"})
    except Exception as exc:
        logger.exception("Erreur envoyer_email")
        return json.dumps({"succes": False, "erreur": str(exc)})