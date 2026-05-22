const db = require('../db');

function timeToMin(t) {
  const [h, m] = t.toString().split(':').map(Number);
  return h * 60 + m;
}

function minToTime(m) {
  const h  = String(Math.floor(m / 60)).padStart(2, '0');
  const mn = String(m % 60).padStart(2, '0');
  return `${h}:${mn}:00`;
}

const JOURS_MAP = {
  'Dimanche': 0,
  'Lundi':    1,
  'Mardi':    2,
  'Mercredi': 3,
  'Jeudi':    4,
  'Vendredi': 5,
  'Samedi':   6,
};

const CABINET_HOURS = {
  debut:         parseInt(process.env.CABINET_HOUR_START   || '9'),
  fin:           parseInt(process.env.CABINET_HOUR_END     || '18'),
  jours_ouverts: (process.env.CABINET_OPEN_DAYS || '1,2,3,4,5')
                   .split(',').map(n => parseInt(n.trim())),
  duree_creneau: parseInt(process.env.CABINET_SLOT_DURATION || '30'),
};

console.log('[OCCUPATION] Config cabinet :', CABINET_HOURS);

const getCreneauxLibres = async (req, res) => {
  const { doctor_id, date } = req.query;

  if (!doctor_id || !date) {
    return res.status(400).json({ error: 'doctor_id et date sont requis' });
  }

  try {
    // CORRECTION BUG 4 : new Date("YYYY-MM-DD") parse en UTC → getDay() retourne
    // le jour précédent en Tunisie/France. Utiliser le constructeur local à la place.
    const [y, m, d] = date.split('-').map(Number);
    const dayOfWeek = new Date(y, m - 1, d).getDay();

    if (!CABINET_HOURS.jours_ouverts.includes(dayOfWeek)) {
      return res.json({
        date,
        doctor_id:      parseInt(doctor_id),
        disponibilites: [],
        count:          0,
        message:        'Cabinet fermé ce jour',
      });
    }

    const [occupations] = await db.query(
      `SELECT heure_debut, heure_fin, type, source, notes
       FROM occupation
       WHERE doctor_id = ? AND date = ?
       ORDER BY heure_debut`,
      [doctor_id, date]
    );

    const plagesOccupees = occupations.map(o => ({
      debut: timeToMin(o.heure_debut),
      fin:   timeToMin(o.heure_fin),
      type:  o.type,
    }));

    const creneaux  = [];
    const debutJour = CABINET_HOURS.debut * 60;
    const finJour   = CABINET_HOURS.fin   * 60;
    const duree     = CABINET_HOURS.duree_creneau;

    for (let t = debutJour; t + duree <= finJour; t += duree) {
      const creneauFin = t + duree;
      const estOccupe  = plagesOccupees.some(
        p => !(creneauFin <= p.debut || t >= p.fin)
      );
      if (!estOccupe) {
        creneaux.push({ start_time: minToTime(t) });
      }
    }

    return res.json({
      date,
      doctor_id:          parseInt(doctor_id),
      disponibilites:     creneaux,
      count:              creneaux.length,
      occupations_count:  occupations.length,
      occupations_detail: occupations.map(o => ({
        de:     o.heure_debut,
        a:      o.heure_fin,
        type:   o.type,
        source: o.source,
        notes:  o.notes,
      })),
    });

  } catch (err) {
    console.error('[OCCUPATION] Erreur getCreneauxLibres :', err.message);
    return res.status(500).json({ error: err.message });
  }
};

const creerOccupation = async ({
  doctorId, date, heureDebut, heureFin,
  type = 'rdv', source = 'mysql',
  googleEventId = null, appointmentId = null, notes = null,
}) => {
  const [result] = await db.query(
    `INSERT INTO occupation
     (doctor_id, date, heure_debut, heure_fin, type, source,
      google_event_id, appointment_id, notes, created_at, updated_at)
     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NOW(), NOW())
     ON DUPLICATE KEY UPDATE
       heure_debut    = VALUES(heure_debut),
       heure_fin      = VALUES(heure_fin),
       type           = VALUES(type),
       appointment_id = VALUES(appointment_id),
       updated_at     = NOW()`,
    [doctorId, date, heureDebut, heureFin, type, source,
     googleEventId, appointmentId, notes]
  );
  console.log(
    `[OCCUPATION] Créée : doctor_id=${doctorId} ${date} ${heureDebut}-${heureFin} (${type})`
  );
  return result.insertId;
};

const supprimerOccupation = async (occupationId) => {
  await db.query(`DELETE FROM occupation WHERE id = ?`, [occupationId]);
  console.log(`[OCCUPATION] Supprimée : id=${occupationId}`);
};

const supprimerParGoogleEventId = async (googleEventId) => {
  const [result] = await db.query(
    `DELETE FROM occupation WHERE google_event_id = ?`,
    [googleEventId]
  );
  if (result.affectedRows > 0) {
    console.log(`[OCCUPATION] Supprimée via google_event_id=${googleEventId}`);
  }
  return result.affectedRows;
};

// CORRECTION BUG 3 : l'ordre des paramètres SQL était inversé.
// NOT (heure_fin <= ? OR heure_debut >= ?) → bind : heureNorm en 1er, heureFin en 2ème
const isCreneauLibre = async (doctorId, date, heureDebut, dureeMin = null) => {
  const duree     = dureeMin || parseInt(process.env.CABINET_SLOT_DURATION || '30');
  const heureNorm = heureDebut.substring(0, 8);
  const debutMin  = timeToMin(heureNorm);
  const finMin    = debutMin + duree;
  const heureFin  = minToTime(finMin);

  const [rows] = await db.query(
    `SELECT id FROM occupation
     WHERE doctor_id = ? AND date = ?
     AND NOT (heure_fin <= ? OR heure_debut >= ?)`,
    [doctorId, date, heureNorm, heureFin]
  );
  return rows.length === 0;
};

const getOccupations = async (doctorId, dateDebut, dateFin) => {
  const [rows] = await db.query(
    `SELECT * FROM occupation
     WHERE doctor_id = ? AND date BETWEEN ? AND ?
     ORDER BY date, heure_debut`,
    [doctorId, dateDebut, dateFin]
  );
  return rows;
};

module.exports = {
  getCreneauxLibres,
  creerOccupation,
  supprimerOccupation,
  supprimerParGoogleEventId,
  isCreneauLibre,
  getOccupations,
  timeToMin,
  minToTime,
  JOURS_MAP,
};