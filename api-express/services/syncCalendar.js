const { getCalendarClient } = require('./googleCalendar');
const db = require('../db');

// Correspondance jour français -> getDay() JavaScript
const JOURS_MAP = {
  'Dimanche': 0,
  'Lundi':    1,
  'Mardi':    2,
  'Mercredi': 3,
  'Jeudi':    4,
  'Vendredi': 5,
  'Samedi':   6,
};

function timeToMin(t) {
  const [h, m] = t.toString().split(':').map(Number);
  return h * 60 + m;
}

function minToTime(m) {
  return `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}:00`;
}

async function syncDisponibilites() {
  console.log('[SYNC] === Démarrage synchronisation Google Calendar ===');

  let calendar;
  try {
    calendar = await getCalendarClient();
  } catch (err) {
    console.error('[SYNC] Impossible de se connecter à Google :', err.message);
    return;
  }

  const [doctors] = await db.query(
    'SELECT id, name, google_calendar_id FROM doctor WHERE google_calendar_id IS NOT NULL'
  );

  if (doctors.length === 0) {
    console.warn('[SYNC] Aucun médecin avec google_calendar_id dans MySQL');
    return;
  }

  const now         = new Date();
  const dans14Jours = new Date(now.getTime() + 14 * 24 * 60 * 60 * 1000);

  for (const doctor of doctors) {
    console.log(`[SYNC] Traitement de ${doctor.name}...`);
    try {
      const response = await calendar.events.list({
        calendarId:   doctor.google_calendar_id,
        timeMin:      now.toISOString(),
        timeMax:      dans14Jours.toISOString(),
        singleEvents: true,
        orderBy:      'startTime',
      });

      const evenements = response.data.items || [];

      for (const event of evenements) {
        if (!event.start || !event.start.dateTime) continue;

        const dateDebut = new Date(event.start.dateTime);
        const dateStr   = dateDebut.toISOString().split('T')[0];
        const heureStr  = `${String(dateDebut.getHours()).padStart(2, '0')}:${String(dateDebut.getMinutes()).padStart(2, '0')}:00`;

        const [[existing]] = await db.query(
          'SELECT id FROM appointments WHERE google_event_id = ?',
          [event.id]
        );

        if (!existing) {
          const [result] = await db.query(
            `INSERT INTO appointments
             (doctor_id, date, time, status, description,
              raw_patient_name, google_event_id, google_calendar_id,
              match_status, synced_at, created_at, updated_at)
             VALUES (?, ?, ?, 'planned', ?, ?, ?, ?, 'unmatched', NOW(), NOW(), NOW())`,
            [
              doctor.id, dateStr, heureStr,
              event.description || null,
              event.summary     || null,
              event.id,
              doctor.google_calendar_id,
            ]
          );

          await db.query(
            `INSERT INTO sync_log
             (action, appointment_id, google_event_id, status, message, created_at)
             VALUES ('sync_from_google', ?, ?, 'success', ?, NOW())`,
            [result.insertId, event.id, `Synchronisé depuis Google : ${event.summary}`]
          );
        }
      }

      console.log(`[SYNC] ${doctor.name} : ${evenements.length} événements traités`);

    } catch (err) {
      console.error(`[SYNC] Erreur pour ${doctor.name} :`, err.message);
      await db.query(
        `INSERT INTO sync_log
         (action, google_event_id, status, message, created_at)
         VALUES ('sync_error', NULL, 'error', ?, NOW())`,
        [`Erreur sync ${doctor.name} : ${err.message}`]
      );
    }
  }

  console.log('[SYNC] === Synchronisation terminée ===');
}

module.exports = { syncDisponibilites, timeToMin, minToTime, JOURS_MAP };
