const db = require('../db');
const { timeToMin, minToTime, JOURS_MAP } = require('../services/syncCalendar');

// GET /api/disponibilites?doctor_id=1&date=2026-03-25
const getCreneauxLibres = async (req, res) => {
  const { doctor_id, date } = req.query;

  if (!doctor_id || !date) {
    return res.status(400).json({ error: 'doctor_id et date requis' });
  }

  try {
    const dateObj = new Date(date);
    const nomJour = Object.keys(JOURS_MAP).find(
      j => JOURS_MAP[j] === dateObj.getDay()
    );

    const [plages] = await db.query(
      'SELECT heure_debut, heure_fin FROM disponibilite WHERE doctor_id = ? AND jour = ?',
      [doctor_id, nomJour]
    );

    if (plages.length === 0) {
      return res.json({
        date,
        doctor_id,
        jour: nomJour,
        disponibilites: [],
        count: 0,
        message: `Le médecin ne travaille pas le ${nomJour}`,
      });
    }

    const [rdvPris] = await db.query(
      `SELECT time FROM appointments
       WHERE doctor_id = ? AND date = ? AND status != 'cancelled'`,
      [doctor_id, date]
    );
    const heuresPrises = rdvPris.map(r => r.time.toString().substring(0, 8));

    const creneaux = [];
    for (const plage of plages) {
      let current = timeToMin(plage.heure_debut);
      const fin   = timeToMin(plage.heure_fin);
      while (current + 30 <= fin) {
        const heure = minToTime(current);
        if (!heuresPrises.includes(heure)) {
          creneaux.push({ start_time: heure });
        }
        current += 30;
      }
    }

    res.json({
      date,
      doctor_id,
      jour: nomJour,
      disponibilites: creneaux,
      count: creneaux.length,
    });

  } catch (err) {
    console.error('[DISPO] Erreur :', err.message);
    res.status(500).json({ error: err.message });
  }
};

const getDisponibilite = async (doctorId, date) => {
  const dateObj = new Date(date);
  const nomJour = Object.keys(JOURS_MAP).find(
    j => JOURS_MAP[j] === dateObj.getDay()
  );
  const [rows] = await db.query(
    'SELECT * FROM disponibilite WHERE doctor_id = ? AND jour = ?',
    [doctorId, nomJour]
  );
  return rows;
};

const upsertDisponibilite = async (doctorId, jour, heureDebut, heureFin) => {
  await db.query(
    `INSERT INTO disponibilite (doctor_id, jour, heure_debut, heure_fin, created_at, updated_at)
     VALUES (?, ?, ?, ?, NOW(), NOW())
     ON DUPLICATE KEY UPDATE
       heure_debut = VALUES(heure_debut),
       heure_fin   = VALUES(heure_fin),
       updated_at  = NOW()`,
    [doctorId, jour, heureDebut, heureFin]
  );
};

module.exports = { getCreneauxLibres, getDisponibilite, upsertDisponibilite };
