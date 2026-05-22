const db = require('../db');

// ═══════════════════════════════════════════════════════════════════════
// CREATE
// ═══════════════════════════════════════════════════════════════════════

/**
 * Crée un nouveau patient dans la table patient.
 * Retourne l'ID inséré.
 */
async function createPatient(name, email, phone) {
  const [rows] = await db.query(
    `INSERT INTO patient (name, email, phone, created_at, updated_at)
     VALUES (?, ?, ?, NOW(), NOW())`,
    [name, email || null, phone || null]
  );
  console.log(`[PATIENT] Créé : ${name} (id=${rows.insertId})`);
  return rows.insertId;
}

// ═══════════════════════════════════════════════════════════════════════
// READ
// ═══════════════════════════════════════════════════════════════════════

/**
 * Retourne tous les patients (avec limite pour éviter les dumps massifs).
 */
async function getAllPatients(limit = 100) {
  const [rows] = await db.query(
    `SELECT id, name, email, phone, created_at, updated_at
     FROM patient
     ORDER BY created_at DESC
     LIMIT ?`,
    [parseInt(limit)]
  );
  return rows;
}

/**
 * Retourne un patient par son ID.
 */
async function getPatientById(id) {
  const [[row]] = await db.query(
    `SELECT id, name, email, phone, created_at, updated_at
     FROM patient WHERE id = ?`,
    [id]
  );
  return row || null;
}

/**
 * Cherche un patient par son numéro de téléphone.
 */
async function findPatientByPhone(phone) {
  const [[row]] = await db.query(
    `SELECT * FROM patient WHERE phone = ? LIMIT 1`,
    [phone]
  );
  return row || null;
}

/**
 * Cherche un patient par son nom (correspondance partielle, insensible à la casse).
 */
async function findPatientByName(name) {
  const [rows] = await db.query(
    `SELECT * FROM patient WHERE LOWER(name) LIKE ? LIMIT 1`,
    [`%${name.toLowerCase()}%`]
  );
  return rows[0] || null;
}

// ═══════════════════════════════════════════════════════════════════════
// UPDATE
// ═══════════════════════════════════════════════════════════════════════

/**
 * Met à jour les informations d'un patient (mise à jour partielle).
 *
 * Usage :
 *   PUT /api/patients/42
 *   { "email": "nouveau@mail.fr", "phone": "+33612345678" }
 *
 * Seuls les champs fournis sont modifiés.
 */
async function updatePatient(id, { name, email, phone }) {
  const fields = [];
  const values = [];

  if (name  !== undefined) { fields.push('name = ?');  values.push(name);  }
  if (email !== undefined) { fields.push('email = ?'); values.push(email); }
  if (phone !== undefined) { fields.push('phone = ?'); values.push(phone); }

  if (fields.length === 0) {
    console.warn(`[PATIENT] updatePatient(${id}) : aucun champ à modifier`);
    return null;
  }

  fields.push('updated_at = NOW()');
  values.push(id);

  const [result] = await db.query(
    `UPDATE patient SET ${fields.join(', ')} WHERE id = ?`,
    values
  );

  if (result.affectedRows === 0) {
    return null;
  }

  console.log(`[PATIENT] Mis à jour : id=${id}`);
  return getPatientById(id);
}

// ═══════════════════════════════════════════════════════════════════════
// DELETE
// ═══════════════════════════════════════════════════════════════════════

/**
 * Supprime un patient par son ID.
 * ⚠️ Si le patient a des RDV liés, la FK les mettra à patient_id=NULL
 * (selon la contrainte ON DELETE de la table appointments).
 */
async function deletePatient(id) {
  const [result] = await db.query(
    `DELETE FROM patient WHERE id = ?`,
    [id]
  );
  if (result.affectedRows > 0) {
    console.log(`[PATIENT] Supprimé : id=${id}`);
  }
  return result.affectedRows > 0;
}

// ═══════════════════════════════════════════════════════════════════════
// HELPERS MÉTIER
// ═══════════════════════════════════════════════════════════════════════

/**
 * Trouve un patient existant (par téléphone) ou le crée s'il est nouveau.
 * Retourne toujours un objet patient avec son id.
 *
 * Utilisé par appointmentController pour lier chaque RDV à un patient réel.
 */
async function findOrCreatePatient(name, phone, email) {
  // Recherche par téléphone (identifiant le plus fiable en vocal)
  if (phone) {
    const patient = await findPatientByPhone(phone);
    if (patient) {
      console.log(`[PATIENT] Trouvé : ${patient.name} (id=${patient.id})`);
      return patient;
    }
  }

  // Patient nouveau : création
  const id = await createPatient(name, email, phone);
  return { id, name, phone, email };
}

module.exports = {
  // CREATE
  createPatient,
  // READ
  getAllPatients,
  getPatientById,
  findPatientByPhone,
  findPatientByName,
  // UPDATE
  updatePatient,
  // DELETE
  deletePatient,
  // Helpers
  findOrCreatePatient,
};