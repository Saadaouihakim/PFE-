const { getCalendarClient } = require('./googleCalendar');
const db = require('../db');

// Tout importer depuis occupationController :
//   - creerOccupation : pour insérer les occupations Google
//   - timeToMin/minToTime/JOURS_MAP : utilitaires (ré-exportés ici pour
//     compatibilité avec d'autres fichiers qui les importeraient encore)
const {
  creerOccupation,
  timeToMin,
  minToTime,
  JOURS_MAP,
} = require('../controllers/occupationController');

// Fuseau horaire du cabinet (défini dans .env via CABINET_TIMEZONE)
const CABINET_TZ = process.env.CABINET_TIMEZONE || 'Europe/Paris';

/**
 * Convertit une dateTime ISO en date "YYYY-MM-DD" et heure "HH:MM:SS"
 * dans le fuseau CABINET_TZ.
 */
function parseDateTimeLocal(isoString) {
  const fmt = new Intl.DateTimeFormat('fr-FR', {
    timeZone: CABINET_TZ,
    year:     'numeric',
    month:    '2-digit',
    day:      '2-digit',
    hour:     '2-digit',
    minute:   '2-digit',
    second:   '2-digit',
    hour12:   false,
  });

  const parts   = fmt.formatToParts(new Date(isoString));
  const get     = type => parts.find(p => p.type === type)?.value || '00';
  const dateStr = `${get('year')}-${get('month')}-${get('day')}`;
  const timeStr = `${get('hour')}:${get('minute')}:${get('second')}`;
  return { dateStr, timeStr };
}

/**
 * Détermine le type d'occupation selon le titre de l'événement Google.
 */
function detectType(summary) {
  const s = (summary || '').toLowerCase();
  if (s.includes('rdv') || s.includes('consultation')) return 'rdv';
  if (s.includes('congé') || s.includes('vacances') || s.includes('absent')) return 'conge';
  if (s.includes('pause') || s.includes('déjeuner')) return 'pause';
  return 'google_event';
}

/**
 * Synchronise les événements Google Calendar de tous les médecins vers MySQL.
 * Chaque événement Google → une ligne dans `occupation`.
 */
async function syncDisponibilites() {
  console.log('[SYNC] === Démarrage synchronisation Google Calendar ===');
  console.log(`[SYNC] Timezone cabinet : ${CABINET_TZ}`);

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
    console.log(`[SYNC] Traitement de ${doctor.name} (${doctor.google_calendar_id})...`);
    try {
      const response = await calendar.events.list({
        calendarId:   doctor.google_calendar_id,
        timeMin:      now.toISOString(),
        timeMax:      dans14Jours.toISOString(),
        singleEvents: true,
        orderBy:      'startTime',
      });

      const evenements = response.data.items || [];
      let nbImportes   = 0;

      // ─── Créer les occupations depuis Google ───────────────────────
      for (const event of evenements) {
        if (!event.start?.dateTime || !event.end?.dateTime) continue;

        const { dateStr, timeStr: heureDebut } = parseDateTimeLocal(event.start.dateTime);
        const { timeStr: heureFin }            = parseDateTimeLocal(event.end.dateTime);

        // Déjà synchronisé ?
        const [[existing]] = await db.query(
          'SELECT id FROM occupation WHERE google_event_id = ?',
          [event.id]
        );
        if (existing) continue;

        const type = detectType(event.summary);

        try {
          const occupationId = await creerOccupation({
            doctorId:      doctor.id,
            date:          dateStr,
            heureDebut,
            heureFin,
            type,
            source:        'google_calendar',
            googleEventId: event.id,
            notes:         event.summary || 'Événement Google sans titre',
          });

          await db.query(
            `INSERT INTO sync_log
             (action, google_event_id, status, message, created_at)
             VALUES ('sync_from_google', ?, 'success', ?, NOW())`,
            [
              event.id,
              `Occupation créée (id=${occupationId}, type=${type}) : ${event.summary || 'sans titre'}`,
            ]
          );

          nbImportes++;
          console.log(
            `[SYNC]   → Occupé : "${event.summary}" le ${dateStr} ${heureDebut}-${heureFin} (type=${type})`
          );
        } catch (err) {
          console.error(`[SYNC]   ✗ Erreur event ${event.id} : ${err.message}`);
        }
      }

      // ─── Nettoyer les occupations Google obsolètes ─────────────────
      const googleIdsActifs = evenements
        .filter(e => e.start?.dateTime)
        .map(e => e.id);

      if (googleIdsActifs.length > 0) {
        const [occupationsObsoletes] = await db.query(
          `SELECT id, google_event_id, notes FROM occupation
           WHERE doctor_id = ?
             AND source = 'google_calendar'
             AND date BETWEEN ? AND ?
             AND google_event_id NOT IN (?)`,
          [
            doctor.id,
            now.toISOString().split('T')[0],
            dans14Jours.toISOString().split('T')[0],
            googleIdsActifs,
          ]
        );

        for (const obs of occupationsObsoletes) {
          await db.query(`DELETE FROM occupation WHERE id = ?`, [obs.id]);
          console.log(`[SYNC]   → Supprimé (plus dans Google) : "${obs.notes}"`);
        }

        if (occupationsObsoletes.length > 0) {
          console.log(
            `[SYNC] ${doctor.name} : ${occupationsObsoletes.length} occupation(s) obsolète(s) nettoyée(s)`
          );
        }
      }

      console.log(
        `[SYNC] ${doctor.name} : ${evenements.length} événement(s) Google, ${nbImportes} nouvelle(s) occupation(s)`
      );

    } catch (err) {
      console.error(`[SYNC] Erreur pour ${doctor.name} :`, err.message);
      await db.query(
        `INSERT INTO sync_log (action, status, message, created_at)
         VALUES ('sync_error', 'error', ?, NOW())`,
        [`Erreur sync ${doctor.name} : ${err.message}`]
      );
    }
  }

  console.log('[SYNC] === Synchronisation terminée ===\n');
}

module.exports = {
  syncDisponibilites,
  parseDateTimeLocal,
  // Ré-exports depuis occupationController pour compatibilité ascendante
  // (au cas où d'autres fichiers importent timeToMin/minToTime depuis ici)
  timeToMin,
  minToTime,
  JOURS_MAP,
};