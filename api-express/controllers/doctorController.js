const db = require('../db');

/**
 * Retourne tous les médecins.
 */
async function getDoctors() {
  const [rows] = await db.query(
    `SELECT id, name, email, phone, specialty, google_calendar_id
     FROM doctor
     ORDER BY id`
  );
  return rows;
}

/**
 * Retourne un médecin par son ID.
 */
async function getDoctorById(id) {
  const [[row]] = await db.query(
    `SELECT id, name, email, phone, specialty, google_calendar_id
     FROM doctor WHERE id = ?`,
    [id]
  );
  return row || null;
}

/**
 * Met à jour les informations d'un médecin.
 *
 * Usage principal : aligner le nom MySQL avec le nom dans scenarios.csv.
 * Exemple : renommer "Doctor A" → "Dr Dupont" avec specialty = "chirurgie"
 *
 *   PUT /api/doctors/1
 *   { "name": "Dr Dupont", "specialty": "chirurgie, implantologie" }
 */
async function updateDoctor(id, { name, specialty, email, phone }) {
  const fields = [];
  const values = [];

  if (name      !== undefined) { fields.push('name = ?');      values.push(name); }
  if (specialty !== undefined) { fields.push('specialty = ?'); values.push(specialty); }
  if (email     !== undefined) { fields.push('email = ?');     values.push(email); }
  if (phone     !== undefined) { fields.push('phone = ?');     values.push(phone); }

  if (fields.length === 0) return null;

  fields.push('updated_at = NOW()');
  values.push(id);

  await db.query(
    `UPDATE doctor SET ${fields.join(', ')} WHERE id = ?`,
    values
  );

  return getDoctorById(id);
}

/**
 * Retourne la liste des médecins formatée pour injection dans le prompt Mistral.
 * Le LLM peut ainsi choisir le bon doctor_id selon la spécialité du motif.
 *
 * Format retourné :
 *   id=1 | Dr Dupont  | spécialité : chirurgie, implantologie
 *   id=2 | Dr Martin  | spécialité : orthodontie, esthétique
 */
async function getDoctorsForLLM() {
  const doctors = await getDoctors();
  if (!doctors.length) return 'Aucun médecin enregistré.';

  return doctors
    .map(d => `id=${d.id} | ${d.name} | spécialité : ${d.specialty || 'généraliste'}`)
    .join('\n');
}

/**
 * Cherche un médecin par son nom (correspondance partielle, insensible à la casse).
 */
async function findDoctorByName(name) {
  const [rows] = await db.query(
    `SELECT id, name, specialty
     FROM doctor
     WHERE LOWER(name) LIKE ? LIMIT 1`,
    [`%${name.toLowerCase()}%`]
  );
  return rows[0] || null;
}

module.exports = {
  getDoctors,
  getDoctorById,
  updateDoctor,
  getDoctorsForLLM,
  findDoctorByName,
};
