const db = require('../db');
const { getCalendarClient } = require('../services/googleCalendar');

async function createAppointment(patientId, doctorId, date, time, reason) {
  const [rows] = await db.query(
    `INSERT INTO appointments
     (patient_id, doctor_id, date, time, reason, status,
      match_status, created_at, updated_at)
     VALUES (?, ?, ?, ?, ?, 'planned', 'unmatched', NOW(), NOW())`,
    [patientId, doctorId, date, time, reason || null]
  );
  return rows.insertId;
}

async function createAppointmentWithCalendar(doctorId, date, heure, nomPatient, telephone, reason) {
  // 1. Récupérer les infos du médecin
  const [[doctor]] = await db.query(
    'SELECT id, name, google_calendar_id FROM doctor WHERE id = ?',
    [doctorId]
  );
  if (!doctor) throw new Error(`Médecin id=${doctorId} introuvable`);
  if (!doctor.google_calendar_id) throw new Error(`Médecin ${doctor.name} sans google_calendar_id`);

  // 2. Calculer heure de fin (+ 30 min)
  const [hh, mm] = heure.substring(0, 5).split(':').map(Number);
  const finDate  = new Date(2000, 0, 1, hh, mm + 30);
  const heureFin = `${String(finDate.getHours()).padStart(2, '0')}:${String(finDate.getMinutes()).padStart(2, '0')}:00`;

  // 3. Créer l'événement dans Google Calendar
  const calendar = await getCalendarClient();
  const event    = await calendar.events.insert({
    calendarId:  doctor.google_calendar_id,
    requestBody: {
      summary:     `RDV - ${nomPatient}`,
      description: `Téléphone : ${telephone || 'non renseigné'}\nMotif : ${reason || 'consultation'}\nPris via répondeur intelligent`,
      start: { dateTime: `${date}T${heure}+01:00`, timeZone: 'Africa/Tunis' },
      end:   { dateTime: `${date}T${heureFin}+01:00`, timeZone: 'Africa/Tunis' },
    },
  });

  // 4. Insérer dans MySQL appointments
  const [result] = await db.query(
    `INSERT INTO appointments
     (doctor_id, date, time, status, reason,
      raw_patient_name, raw_patient_phone,
      google_event_id, google_calendar_id,
      match_status, synced_at, created_at, updated_at)
     VALUES (?, ?, ?, 'planned', ?, ?, ?, ?, ?, 'unmatched', NOW(), NOW(), NOW())`,
    [
      doctorId, date, heure,
      reason || 'consultation',
      nomPatient, telephone || '',
      event.data.id, doctor.google_calendar_id,
    ]
  );

  // 5. Insérer dans sync_log
  await db.query(
    `INSERT INTO sync_log
     (action, appointment_id, google_event_id, status, message, created_at)
     VALUES ('create_rdv', ?, ?, 'success', ?, NOW())`,
    [
      result.insertId,
      event.data.id,
      `RDV créé pour ${nomPatient} le ${date} à ${heure} avec ${doctor.name}`,
    ]
  );

  console.log(`[RDV] Créé : ${nomPatient} — ${date} ${heure} — ${doctor.name}`);

  return {
    success:         true,
    appointment_id:  result.insertId,
    google_event_id: event.data.id,
    date,
    heure,
    doctor:          doctor.name,
    nom_patient:     nomPatient,
  };
}

module.exports = { createAppointment, createAppointmentWithCalendar };
