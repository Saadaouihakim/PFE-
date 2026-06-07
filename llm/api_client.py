# -*- coding: utf-8 -*-
"""
api_client.py — Client HTTP pour l'API Express du cabinet dentaire.

Toutes les opérations agenda passent par l'API REST Express (Node.js) :
  - GET    /api/disponibilites              → créneaux libres
  - GET    /api/doctors                     → liste des praticiens
  - POST   /api/rdv/creer                   → réservation (Google Calendar + MySQL)
  - PUT    /api/appointments/:id            → modifier un RDV                🆕
  - PATCH  /api/appointments/:id/cancel     → annuler un RDV                 🆕
  - GET    /api/appointments/patient/:id    → RDV actifs d'un patient        🆕
  - GET    /api/patients                    → liste patients
  - GET    /api/patients/:id                → patient par ID
  - GET    /api/patients/phone/:phone       → recherche par téléphone
  - POST   /api/patients                    → créer patient
  - PUT    /api/patients/:id                → modifier patient
  - DELETE /api/patients/:id                → supprimer patient
  - GET    /api/config                      → configuration du cabinet       🆕
  - GET    /api/config/:cle                 → une clé de configuration       🆕
  - POST   /api/conversations/save          → enregistrement batch d'appel   🆕
  - POST   /api/email/envoyer               → envoyer email
  - GET    /api/health                      → santé de l'API

URL de base : variable d'environnement EXPRESS_API_URL
              (défaut : http://localhost:3000/api)
"""

from __future__ import annotations

import logging
import os
from datetime import date, datetime
from typing import Any, Dict, List, Optional

import requests

logger = logging.getLogger(__name__)

API_BASE: str = os.getenv("EXPRESS_API_URL", "http://localhost:3000/api")
API_TIMEOUT: int = int(os.getenv("API_TIMEOUT", "10"))

_session = requests.Session()
_session.headers.update({"Content-Type": "application/json", "Accept": "application/json"})


# ═══════════════════════════════════════════════════════════════════════
# HELPERS HTTP
# ═══════════════════════════════════════════════════════════════════════

def _get(path: str, params: Optional[Dict[str, Any]] = None) -> Optional[Any]:
    """GET générique avec gestion d'erreur unifiée."""
    url = f"{API_BASE}{path}"
    try:
        resp = _session.get(url, params=params, timeout=API_TIMEOUT)
        resp.raise_for_status()
        return resp.json()
    except requests.exceptions.ConnectionError:
        logger.error("API Express non accessible : %s", url)
    except requests.exceptions.Timeout:
        logger.error("Timeout sur GET %s", path)
    except requests.exceptions.HTTPError as exc:
        if exc.response.status_code == 404:
            # 404 souvent légitime (patient introuvable), pas d'erreur log
            return None
        logger.error(
            "HTTP %s sur GET %s : %s",
            exc.response.status_code, path, exc.response.text[:200],
        )
    except Exception:
        logger.exception("Erreur GET %s", path)
    return None


def _post(path: str, payload: Dict[str, Any]) -> Optional[Any]:
    """POST générique avec gestion d'erreur unifiée."""
    url = f"{API_BASE}{path}"
    try:
        resp = _session.post(url, json=payload, timeout=API_TIMEOUT)
        resp.raise_for_status()
        return resp.json()
    except requests.exceptions.ConnectionError:
        logger.error("API Express non accessible : %s", url)
    except requests.exceptions.Timeout:
        logger.error("Timeout sur POST %s", path)
    except requests.exceptions.HTTPError as exc:
        logger.error(
            "HTTP %s sur POST %s : %s",
            exc.response.status_code, path, exc.response.text[:200],
        )
    except Exception:
        logger.exception("Erreur POST %s", path)
    return None


def _put(path: str, payload: Dict[str, Any]) -> Optional[Any]:
    """PUT générique avec gestion d'erreur unifiée."""
    url = f"{API_BASE}{path}"
    try:
        resp = _session.put(url, json=payload, timeout=API_TIMEOUT)
        resp.raise_for_status()
        return resp.json()
    except requests.exceptions.ConnectionError:
        logger.error("API Express non accessible : %s", url)
    except requests.exceptions.Timeout:
        logger.error("Timeout sur PUT %s", path)
    except requests.exceptions.HTTPError as exc:
        # On remonte le corps de l'erreur métier (ex: créneau pris, RDV introuvable)
        try:
            return exc.response.json()
        except Exception:
            logger.error(
                "HTTP %s sur PUT %s : %s",
                exc.response.status_code, path, exc.response.text[:200],
            )
    except Exception:
        logger.exception("Erreur PUT %s", path)
    return None


def _patch(path: str, payload: Optional[Dict[str, Any]] = None) -> Optional[Any]:
    """PATCH générique avec gestion d'erreur unifiée."""
    url = f"{API_BASE}{path}"
    try:
        resp = _session.patch(url, json=payload or {}, timeout=API_TIMEOUT)
        resp.raise_for_status()
        return resp.json()
    except requests.exceptions.ConnectionError:
        logger.error("API Express non accessible : %s", url)
    except requests.exceptions.Timeout:
        logger.error("Timeout sur PATCH %s", path)
    except requests.exceptions.HTTPError as exc:
        # On remonte le corps de l'erreur métier
        try:
            return exc.response.json()
        except Exception:
            logger.error(
                "HTTP %s sur PATCH %s : %s",
                exc.response.status_code, path, exc.response.text[:200],
            )
    except Exception:
        logger.exception("Erreur PATCH %s", path)
    return None


def _delete(path: str) -> Optional[Any]:
    """DELETE générique avec gestion d'erreur unifiée."""
    url = f"{API_BASE}{path}"
    try:
        resp = _session.delete(url, timeout=API_TIMEOUT)
        resp.raise_for_status()
        return resp.json()
    except requests.exceptions.ConnectionError:
        logger.error("API Express non accessible : %s", url)
    except requests.exceptions.HTTPError as exc:
        logger.error(
            "HTTP %s sur DELETE %s : %s",
            exc.response.status_code, path, exc.response.text[:200],
        )
    except Exception:
        logger.exception("Erreur DELETE %s", path)
    return None


# ═══════════════════════════════════════════════════════════════════════
# MODÈLES DE DONNÉES
# ═══════════════════════════════════════════════════════════════════════

class Creneau:
    """Créneau disponible retourné par l'API."""

    __slots__ = ("heure", "doctor_id", "doctor_name", "date_str")

    def __init__(
        self,
        heure: str,
        doctor_id: int,
        doctor_name: str,
        date_str: str,
    ) -> None:
        self.heure = heure          # "09:00:00"
        self.doctor_id = doctor_id
        self.doctor_name = doctor_name
        self.date_str = date_str    # "YYYY-MM-DD"

    def __str__(self) -> str:
        try:
            dt = datetime.strptime(f"{self.date_str} {self.heure}", "%Y-%m-%d %H:%M:%S")
            return f"{dt.strftime('%A %d %B à %Hh%M')} avec {self.doctor_name}"
        except ValueError:
            return f"{self.date_str} {self.heure} avec {self.doctor_name}"

    def label_court(self) -> str:
        """Retourne l'heure courte, ex: '09h00'."""
        return self.heure[:5].replace(":", "h")


class RendezVous:
    """Rendez-vous créé avec succès."""

    __slots__ = (
        "appointment_id", "google_event_id",
        "date_str", "heure", "doctor_name", "patient_nom",
    )

    def __init__(self, data: Dict[str, Any]) -> None:
        self.appointment_id = data.get("appointment_id")
        self.google_event_id = data.get("google_event_id")
        self.date_str = data.get("date")
        self.heure = data.get("heure")
        self.doctor_name = data.get("doctor")
        self.patient_nom = data.get("nom_patient")

    def resume(self) -> str:
        """Résumé du RDV pour confirmation vocale."""
        label = self._format_datetime()
        return f"RDV confirmé pour {self.patient_nom} le {label} avec {self.doctor_name}"

    def date_heure_str(self) -> str:
        return self._format_datetime()

    def _format_datetime(self) -> str:
        try:
            dt = datetime.strptime(
                f"{self.date_str} {self.heure}", "%Y-%m-%d %H:%M:%S"
            )
            return dt.strftime("%A %d %B à %Hh%M")
        except Exception:
            return f"{self.date_str} {self.heure}"


# ═══════════════════════════════════════════════════════════════════════
# API : DISPONIBILITÉS
# ═══════════════════════════════════════════════════════════════════════

def get_disponibilites(
    doctor_id: int,
    date_souhait: date,
    max_creneaux: int = 3,
) -> List[Creneau]:
    """Récupère les créneaux libres via GET /api/disponibilites."""
    data = _get("/disponibilites", params={
        "doctor_id": doctor_id,
        "date": date_souhait.strftime("%Y-%m-%d"),
    })
    if not data:
        return []

    dispos = data.get("disponibilites", [])
    if not dispos:
        logger.info(
            "Aucun créneau pour doctor_id=%d le %s", doctor_id, date_souhait,
        )
        return []

    doctor_name = get_doctor_name(doctor_id) or f"Docteur #{doctor_id}"

    creneaux = [
        Creneau(
            heure=c["start_time"],
            doctor_id=doctor_id,
            doctor_name=doctor_name,
            date_str=date_souhait.strftime("%Y-%m-%d"),
        )
        for c in dispos[:max_creneaux]
    ]
    logger.info(
        "Disponibilités doctor_id=%d le %s : %d créneaux",
        doctor_id, date_souhait, len(creneaux),
    )
    return creneaux


# ═══════════════════════════════════════════════════════════════════════
# API : MÉDECINS
# ═══════════════════════════════════════════════════════════════════════

def get_doctors() -> List[Dict[str, Any]]:
    """Retourne la liste des médecins."""
    data = _get("/doctors")
    return data if isinstance(data, list) else []


def get_doctor_name(doctor_id: int) -> Optional[str]:
    """Retourne le nom d'un médecin par son ID."""
    data = _get(f"/doctors/{doctor_id}")
    return data.get("name") if data else None


def doctor_id_pour_motif(motif: str) -> int:
    """
    Routage motif → doctor_id basé sur les spécialités en BDD.
    Retourne l'ID du premier médecin correspondant, ou 1 par défaut.
    """
    motif_lower = motif.lower()
    doctors = get_doctors()

    routing: Dict[str, List[str]] = {
        "implant": ["implant", "implantologie"],
        "chirurgie": ["chirurgie", "extraction", "paro", "greffe"],
        "ortho": ["orthodontie", "bague", "appareil"],
        "esthétique": ["esthétique", "facette", "blanchiment"],
        "soin général": ["détartrage", "contrôle", "visite", "bilan", "soin", "prothèse"],
    }

    for doctor in doctors:
        specialty = (doctor.get("specialty") or "").lower()
        for _, keywords in routing.items():
            if any(kw in motif_lower for kw in keywords):
                if any(kw in specialty for kw in keywords):
                    logger.info(
                        "Routage '%s' → %s (id=%d)", motif, doctor["name"], doctor["id"],
                    )
                    return doctor["id"]

    return doctors[0]["id"] if doctors else 1


# ═══════════════════════════════════════════════════════════════════════
# API : PATIENTS (CRUD complet)
# ═══════════════════════════════════════════════════════════════════════

def find_patient_by_phone(phone: str) -> Optional[Dict[str, Any]]:
    """Recherche un patient par téléphone."""
    return _get(f"/patients/phone/{phone}")


def get_patient_by_id(patient_id: int) -> Optional[Dict[str, Any]]:
    """Récupère un patient par son ID."""
    return _get(f"/patients/{patient_id}")


def get_all_patients(limit: int = 100) -> List[Dict[str, Any]]:
    """Liste tous les patients."""
    data = _get("/patients", params={"limit": limit})
    return data if isinstance(data, list) else []


def create_patient(
    name: str,
    phone: Optional[str] = None,
    email: Optional[str] = None,
    address: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    payload = {"name": name}
    if phone:
        payload["phone"] = phone
    if email:
        payload["email"] = email
    if address:
        payload["address"] = address

    data = _post("/patients", payload)
    logger.info("create_patient → réponse brute : %s", data)

    if not data:
        return None

    # Accepte "patientId" (format Express) ET "id" (format standard)
    patient_id = data.get("patientId") or data.get("id")
    if patient_id:
        logger.info("Patient créé : %s (id=%s)", name, patient_id)
        return {
            "id": patient_id, "name": name,
            "phone": phone, "email": email, "address": address,
        }

    logger.error("create_patient → format inattendu : %s", data)
    return None


def update_patient(
    patient_id: int,
    name: Optional[str] = None,
    phone: Optional[str] = None,
    email: Optional[str] = None,
    address: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Met à jour un patient (mise à jour partielle)."""
    payload: Dict[str, Any] = {}
    if name is not None:
        payload["name"] = name
    if phone is not None:
        payload["phone"] = phone
    if email is not None:
        payload["email"] = email
    if address is not None:
        payload["address"] = address

    if not payload:
        logger.warning("update_patient(%d) : aucun champ à modifier", patient_id)
        return None

    data = _put(f"/patients/{patient_id}", payload)
    if data:
        logger.info("Patient mis à jour : id=%d", patient_id)
    return data


def delete_patient(patient_id: int) -> bool:
    """Supprime un patient."""
    data = _delete(f"/patients/{patient_id}")
    return bool(data and data.get("success"))


# ═══════════════════════════════════════════════════════════════════════
# API : RÉSERVATION
# ═══════════════════════════════════════════════════════════════════════

def reserver_rdv(
    creneau: Creneau,
    patient_nom: str,
    motif: str,
    telephone: Optional[str] = None,
) -> Optional[RendezVous]:
    """
    Crée le RDV via POST /api/rdv/creer.
    L'API Express crée simultanément :
      - l'événement Google Calendar
      - l'enregistrement MySQL (appointments + occupation)
      - une ligne dans sync_log
    """
    payload = {
        "doctor_id": creneau.doctor_id,
        "date": creneau.date_str,
        "heure": creneau.heure,
        "nom_patient": patient_nom,
        "telephone": telephone or "",
        "reason": motif,
    }

    logger.info(
        "Réservation : %s le %s %s avec doctor_id=%d",
        patient_nom, creneau.date_str, creneau.heure, creneau.doctor_id,
    )

    data = _post("/rdv/creer", payload)
    if not data or not data.get("success"):
        logger.error("Échec création RDV : %s", data)
        return None

    rdv = RendezVous(data)
    logger.info("RDV créé : %s (event=%s)", rdv.resume(), rdv.google_event_id)
    return rdv


# ═══════════════════════════════════════════════════════════════════════
# 🆕 API : APPOINTMENTS — modification / annulation / lecture
# ═══════════════════════════════════════════════════════════════════════

def update_appointment(
    appointment_id: int,
    date: Optional[str] = None,
    time: Optional[str] = None,
    reason: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Modifie un RDV existant via PUT /api/appointments/:id.
    Au moins un des paramètres date / time / reason doit être fourni.

    Retourne le dict de réponse de l'API (avec success: bool).
    """
    payload: Dict[str, Any] = {}
    if date is not None:
        payload["date"] = date
    if time is not None:
        payload["time"] = time
    if reason is not None:
        payload["reason"] = reason

    if not payload:
        logger.warning("update_appointment(%d) : aucun champ à modifier", appointment_id)
        return {"success": False, "message": "Aucun champ à modifier"}

    data = _put(f"/appointments/{appointment_id}", payload)
    if data and data.get("success"):
        logger.info("RDV mis à jour : id=%d", appointment_id)
    return data


def cancel_appointment(appointment_id: int) -> Optional[Dict[str, Any]]:
    """Annule un RDV via PATCH /api/appointments/:id/cancel."""
    data = _patch(f"/appointments/{appointment_id}/cancel")
    if data and data.get("success"):
        logger.info("RDV annulé : id=%d", appointment_id)
    return data


def get_active_appointments(patient_id: int) -> List[Dict[str, Any]]:
    """Liste les RDV actifs (futurs, non annulés) d'un patient."""
    data = _get(f"/appointments/patient/{patient_id}")
    return data if isinstance(data, list) else []


# ═══════════════════════════════════════════════════════════════════════
# 🆕 API : CONFIG CABINET
# ═══════════════════════════════════════════════════════════════════════

def get_cabinet_config(cle: Optional[str] = None) -> Optional[Any]:
    """
    Récupère la configuration du cabinet via GET /api/config.
    Si `cle` est fournie, retourne uniquement cette valeur ; sinon tout.
    """
    if cle:
        return _get(f"/config/{cle}")
    return _get("/config")


# ═══════════════════════════════════════════════════════════════════════
# 🆕 API : CONVERSATIONS (enregistrement batch)
# ═══════════════════════════════════════════════════════════════════════

def save_conversation(
    phone_number: str,
    messages: List[Dict[str, str]],
    patient_id: Optional[int] = None,
    duration: Optional[float] = None,
    summary: Optional[str] = None,
    recording_url: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Persiste une conversation complète et tous ses messages côté MySQL
    en une seule transaction.

    Appelé par ConversationManager.end_call() à la fin de chaque appel.
    """
    payload = {
        "phoneNumber":  phone_number or "",
        "patientId":    patient_id,
        "duration":     int(duration) if duration is not None else None,
        "summary":      summary,
        "recordingUrl": recording_url,
        "messages":     messages,
    }
    data = _post("/conversations/save", payload)
    if data and data.get("success"):
        logger.info(
            "Conversation enregistrée : id=%s (%s messages)",
            data.get("conversationId"), data.get("messageCount"),
        )
        return data
    logger.error("Échec enregistrement conversation pour %s", phone_number)
    return None


# ═══════════════════════════════════════════════════════════════════════
# API : EMAIL
# ═══════════════════════════════════════════════════════════════════════

def envoyer_email(
    destinataire: str,
    sujet: str,
    message: str,
    type_email: str = "info_generale",
) -> Optional[Dict[str, Any]]:
    """
    Envoie un email via l'API Express.

    type_email : 'confirmation_rdv' | 'reponse_question' | 'info_generale'
    """
    payload = {
        "to": destinataire,
        "subject": sujet,
        "body": message,
        "type": type_email,
    }
    data = _post("/email/envoyer", payload)
    if data and data.get("success"):
        logger.info("Email envoyé à %s : %s", destinataire, sujet)
        return data
    logger.error("Échec envoi email à %s", destinataire)
    return None


# ═══════════════════════════════════════════════════════════════════════
# HEALTH CHECK
# ═══════════════════════════════════════════════════════════════════════

def check_api_available() -> bool:
    """Vérifie que l'API Express est accessible."""
    data = _get("/health")
    if data and data.get("status") == "ok":
        logger.info("API Express OK — MySQL: %s", data.get("mysql"))
        return True
    logger.error("API Express non accessible ou MySQL en erreur")
    return False