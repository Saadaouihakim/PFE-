// backend/controllers/appointmentController.js
// ═══════════════════════════════════════════════════════════════════════
// Contrôleur des rendez-vous : création, modification, annulation
// Version sans migration (utilise uniquement les colonnes existantes)
// ═══════════════════════════════════════════════════════════════════════

const db                      = require('../db');
const { getCalendarClient }   = require('../services/googleCalendar');
const { findOrCreatePatient } = require('./patientController');
const {
  isCreneauLibre,
  creerOccupation,
  libererOccupation,
} = require('./occupationController');

const CABINET_TZ = process.env.CABINET_TIMEZONE || 'Europe/Paris';

// ─────────────────────────────────────────────────────────────────
// HELPERS
// ─────────────────────────────────────────────────────────────────

/** Calcule l'heure de fin (HH:MM:SS) à partir d'une heure de début. */
function calculerHeureFin(heureDebut, dureeMin = null) {
  const duree = dureeMin || parseInt(process.env.CABINET_SLOT_DURATION || '30');
  const [hh, mm] = heureDebut.split(':').map(Number);
  const total = hh * 60 + mm + duree;
  return `${String(Math.floor(total / 60)).padStart(2, '0')}:${String(total % 60).padStart(2, '0')}:00`;
}

/** Vérifie qu'une date+heure n'est pas dans le passé. */
function estDansLePasse(date, heure) {
  const cible = new Date(`${date}T${heure}`);
  return cible.getTime() < Date.now();
}

/** Récupère un RDV avec les infos du médecin, du patient et de l'occupation. */
async function getAppointmentFull(appointmentId) {
  const [[row]] = await db.query(
    `SELECT a.id, a.patient_id, a.doctor_id, a.date, a.time, a.reason, a.status,
            d.name AS doctor_name, d.google_calendar_id,
            p.name AS patient_name, p.phone AS patient_phone,
            o.google_event_id, o.id AS occupation_id
       FROM appointments a
       LEFT JOIN doctor   d ON d.id = a.doctor_id
       LEFT JOIN patients p ON p.id = a.patient_id
       LEFT JOIN occupation o ON o.appointment_id = a.id
      WHERE a.id = ?`,
    [appointmentId]
  );
  return row || null;
}

// ─────────────────────────────────────────────────────────────────
// CRÉATION (fonctions existantes — INCHANGÉES)
// ─────────────────────────────────────────────────────────────────

async function createAppointment(patientId, doctorId, date, time, reason) {
  const [rows] = await db.query(
    `INSERT INTO appointments
     (patient_id, doctor_id, date, time, reason, status, match_status, created_at, updated_at)
     VALUES (?, ?, ?, ?, ?, 'planned', 'matched', NOW(), NOW())`,
    [patientId, doctorId, date, time, reason || null]
  );
  return rows.insertId;
}

async function createAppointmentWithCalendar(
  doctorId, date, heure, nomPatient, telephone, reason
) {
  const [[doctor]] = await db.query(
    `SELECT id, name, google_calendar_id FROM doctor WHERE id = ?`,
    [doctorId]
  );
  if (!doctor) throw new Error(`Médecin id=${doctorId} introuvable`);
  if (!doctor.google_calendar_id) throw new Error(`Médecin ${doctor.name} sans google_calendar_id configuré`);

  const heureNorm = heure.substring(0, 8);
  const libre     = await isCreneauLibre(doctorId, date, heureNorm);
  if (!libre) throw new Error(`Créneau ${date} ${heureNorm} déjà occupé pour ${doctor.name}`);

  let patientId = null;
  if (nomPatient) {
    try {
      const patient = await findOrCreatePatient(nomPatient, telephone || null, null);
      patientId = patient.id;
    } catch (e) {
      console.warn('[RDV] Impossible de lier le patient :', e.message);
    }
  }

  const heureFin = calculerHeureFin(heureNorm);

  const calendar = await getCalendarClient();
  const event    = await calendar.events.insert({
    calendarId:  doctor.google_calendar_id,
    requestBody: {
      summary:     `RDV - ${nomPatient}`,
      description: [
        `Téléphone : ${telephone || 'non renseigné'}`,
        `Motif     : ${reason || 'consultation'}`,
        `Créé via  : répondeur vocal automatique`,
      ].join('\n'),
      start: { dateTime: `${date}T${heureNorm}`, timeZone: CABINET_TZ },
      end:   { dateTime: `${date}T${heureFin}`,  timeZone: CABINET_TZ },
      reminders: {
        useDefault: false,
        overrides:  [
          { method: 'email', minutes: 1440 },
          { method: 'popup', minutes: 30   },
        ],
      },
    },
  });

  const googleEventId = event.data.id;

  const [apptResult] = await db.query(
    `INSERT INTO appointments
     (patient_id, doctor_id, date, time, reason, status, match_status, created_at, updated_at)
     VALUES (?, ?, ?, ?, ?, 'planned', 'matched', NOW(), NOW())`,
    [patientId, doctorId, date, heureNorm, reason || null]
  );
  const appointmentId = apptResult.insertId;

  await creerOccupation({
    doctorId,
    date,
    heureDebut:    heureNorm,
    heureFin,
    type:          'rdv',
    source:        'mysql',
    googleEventId,
    appointmentId,
    notes:         `RDV ${nomPatient} - ${reason || 'consultation'}`,
  });

  await db.query(
    `INSERT INTO sync_log
     (action, appointment_id, google_event_id, status, message, created_at)
     VALUES ('create_rdv', ?, ?, 'success', ?, NOW())`,
    [appointmentId, googleEventId, `RDV créé pour ${nomPatient} le ${date} à ${heureNorm} avec ${doctor.name}`]
  );

  console.log(`[RDV] ✓ ${nomPatient} — ${date} ${heureNorm}-${heureFin} — ${doctor.name} (event=${googleEventId})`);

  return {
    success:         true,
    appointment_id:  appointmentId,
    google_event_id: googleEventId,
    date,
    heure:           heureNorm,
    heure_fin:       heureFin,
    doctor:          doctor.name,
    nom_patient:     nomPatient,
  };
}

// ─────────────────────────────────────────────────────────────────
// MODIFICATION D'UN RDV (sans colonnes previous_date / previous_time)
// ─────────────────────────────────────────────────────────────────

/**
 * Modifie un RDV existant (date, heure et/ou motif).
 * - Refuse si RDV introuvable, annulé, terminé ou dans le passé.
 * - Vérifie la disponibilité du nouveau créneau.
 * - Met à jour Google Calendar, occupation et appointments.
 * - L'ancien créneau est tracé dans sync_log.
 */
async function updateAppointment(appointmentId, changes) {
  const { date: newDate, time: newTime, reason: newReason } = changes || {};

  const rdv = await getAppointmentFull(appointmentId);
  if (!rdv) {
    return { success: false, message: 'Rendez-vous introuvable', error_code: 'NOT_FOUND' };
  }
  if (rdv.status === 'cancelled') {
    return { success: false, message: 'Ce rendez-vous est déjà annulé', error_code: 'ALREADY_CANCELLED' };
  }
  if (rdv.status === 'completed') {
    return { success: false, message: 'Ce rendez-vous est déjà terminé', error_code: 'ALREADY_COMPLETED' };
  }

  const ancienneDate  = rdv.date.toISOString().split('T')[0];
  const ancienneHeure = rdv.time;
  const dateFinale    = newDate  || ancienneDate;
  const heureFinale   = (newTime || rdv.time).substring(0, 8);

  if (estDansLePasse(dateFinale, heureFinale)) {
    return { success: false, message: 'Impossible de programmer un RDV dans le passé', error_code: 'PAST_DATE' };
  }

  const creneauChange = !!(newDate || newTime);

  if (creneauChange) {
    const libre = await isCreneauLibre(
      rdv.doctor_id, dateFinale, heureFinale, appointmentId,
    );
    if (!libre) {
      return {
        success: false,
        message: `Créneau ${dateFinale} ${heureFinale} déjà occupé pour ${rdv.doctor_name}`,
        error_code: 'SLOT_BUSY',
      };
    }
  }

  const heureFin = calculerHeureFin(heureFinale);
  if (rdv.google_event_id && rdv.google_calendar_id) {
    try {
      const calendar = await getCalendarClient();
      await calendar.events.patch({
        calendarId: rdv.google_calendar_id,
        eventId:    rdv.google_event_id,
        requestBody: {
          start: { dateTime: `${dateFinale}T${heureFinale}`, timeZone: CABINET_TZ },
          end:   { dateTime: `${dateFinale}T${heureFin}`,    timeZone: CABINET_TZ },
          description: [
            `Téléphone : ${rdv.patient_phone || 'non renseigné'}`,
            `Motif     : ${newReason || rdv.reason || 'consultation'}`,
            `Modifié via : répondeur vocal automatique`,
          ].join('\n'),
        },
      });
    } catch (e) {
      console.error('[UPDATE RDV] Échec Google Calendar :', e.message);
    }
  }

  if (creneauChange && rdv.occupation_id) {
    await db.query(
      `UPDATE occupation
          SET date = ?, heure_debut = ?, heure_fin = ?, updated_at = NOW()
        WHERE id = ?`,
      [dateFinale, heureFinale, heureFin, rdv.occupation_id]
    );
  }

  await db.query(
    `UPDATE appointments
        SET date = ?, time = ?, reason = ?, updated_at = NOW()
      WHERE id = ?`,
    [dateFinale, heureFinale, newReason || rdv.reason, appointmentId]
  );

  await db.query(
    `INSERT INTO sync_log
     (action, appointment_id, google_event_id, status, message, created_at)
     VALUES ('update_rdv', ?, ?, 'success', ?, NOW())`,
    [
      appointmentId, rdv.google_event_id,
      `RDV ${appointmentId} déplacé de ${ancienneDate} ${ancienneHeure} `
      + `vers ${dateFinale} ${heureFinale}`
      + (newReason ? ` (nouveau motif: ${newReason})` : ''),
    ]
  );

  console.log(`[RDV] ✓ MODIFIÉ id=${appointmentId} → ${dateFinale} ${heureFinale}`);

  return {
    success: true,
    appointment_id: appointmentId,
    date: dateFinale,
    time: heureFinale,
    reason: newReason || rdv.reason,
    doctor: rdv.doctor_name,
    message: 'Rendez-vous modifié avec succès',
  };
}

// ─────────────────────────────────────────────────────────────────
// ANNULATION D'UN RDV (version minimaliste — sans raison)
// ─────────────────────────────────────────────────────────────────

/**
 * Annule un RDV existant.
 * - Refuse si RDV introuvable, déjà annulé ou déjà terminé.
 * - Supprime l'événement Google Calendar.
 * - Libère la ligne dans `occupation`.
 * - Passe le statut à 'cancelled'.
 */
async function cancelAppointment(appointmentId) {
  const rdv = await getAppointmentFull(appointmentId);
  if (!rdv) {
    return { success: false, message: 'Rendez-vous introuvable', error_code: 'NOT_FOUND' };
  }
  if (rdv.status === 'cancelled') {
    return { success: false, message: 'Ce rendez-vous est déjà annulé', error_code: 'ALREADY_CANCELLED' };
  }
  if (rdv.status === 'completed') {
    return { success: false, message: 'Ce rendez-vous est déjà terminé', error_code: 'ALREADY_COMPLETED' };
  }

  // 1. Supprimer l'événement Google Calendar
  if (rdv.google_event_id && rdv.google_calendar_id) {
    try {
      const calendar = await getCalendarClient();
      await calendar.events.delete({
        calendarId: rdv.google_calendar_id,
        eventId:    rdv.google_event_id,
      });
    } catch (e) {
      // 410 = déjà supprimé, 404 = introuvable : on ignore silencieusement
      if (e.code !== 410 && e.code !== 404) {
        console.error('[CANCEL RDV] Échec Google Calendar :', e.message);
      }
    }
  }

  // 2. Libérer le créneau dans occupation
  if (rdv.occupation_id) {
    if (typeof libererOccupation === 'function') {
      await libererOccupation(rdv.occupation_id);
    } else {
      await db.query(`DELETE FROM occupation WHERE id = ?`, [rdv.occupation_id]);
    }
  }

  // 3. Marquer le RDV comme annulé
  await db.query(
    `UPDATE appointments
        SET status = 'cancelled', updated_at = NOW()
      WHERE id = ?`,
    [appointmentId]
  );

  // 4. Log
  await db.query(
    `INSERT INTO sync_log
     (action, appointment_id, google_event_id, status, message, created_at)
     VALUES ('cancel_rdv', ?, ?, 'success', ?, NOW())`,
    [appointmentId, rdv.google_event_id, `RDV ${appointmentId} annulé`]
  );

  console.log(`[RDV] ✓ ANNULÉ id=${appointmentId}`);

  return {
    success: true,
    appointment_id: appointmentId,
    message: 'Rendez-vous annulé avec succès',
  };
}

// ─────────────────────────────────────────────────────────────────
// LECTURE — utile pour le LLM avant un update/cancel
// ─────────────────────────────────────────────────────────────────

/** Liste les RDV actifs (non annulés / non terminés, futurs) d'un patient. */
async function getActiveAppointmentsByPatient(patientId) {
  const [rows] = await db.query(
    `SELECT a.id, a.date, a.time, a.reason, a.status,
            d.id AS doctor_id, d.name AS doctor_name
       FROM appointments a
       LEFT JOIN doctor d ON d.id = a.doctor_id
      WHERE a.patient_id = ?
        AND a.status NOT IN ('cancelled', 'completed')
        AND CONCAT(a.date, ' ', a.time) >= NOW()
      ORDER BY a.date ASC, a.time ASC`,
    [patientId]
  );
  return rows;
}

module.exports = {
  createAppointment,
  createAppointmentWithCalendar,
  updateAppointment,
  cancelAppointment,
  getActiveAppointmentsByPatient,
};