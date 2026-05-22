const db                      = require('../db');
const { getCalendarClient }   = require('../services/googleCalendar');
const { findOrCreatePatient } = require('./patientController');
const { isCreneauLibre, creerOccupation } = require('./occupationController');

const CABINET_TZ = process.env.CABINET_TIMEZONE || 'Europe/Paris';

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

  const dureeMin = parseInt(process.env.CABINET_SLOT_DURATION || '30');
  const [hh, mm] = heureNorm.split(':').map(Number);
  const totalMin = hh * 60 + mm + dureeMin;
  const heureFin = `${String(Math.floor(totalMin / 60)).padStart(2, '0')}:${String(totalMin % 60).padStart(2, '0')}:00`;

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

module.exports = { createAppointment, createAppointmentWithCalendar };