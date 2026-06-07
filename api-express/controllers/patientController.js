// backend/controllers/patientController.js
// ═══════════════════════════════════════════════════════════════════════
// Contrôleur des patients : CRUD + helpers métier
// ═══════════════════════════════════════════════════════════════════════

const db = require('../db');

// ⚠️ IMPORTANT : ce fichier utilise la table `patient` (au singulier).
// Si ta BD utilise `patients` (pluriel), remplace partout dans ce fichier.
// Vérifie avec : SHOW TABLES LIKE 'patient%';

// ═══════════════════════════════════════════════════════════════════════
// CREATE
// ═══════════════════════════════════════════════════════════════════════

/**
 * Crée un nouveau patient dans la table patient.
 * Retourne l'ID inséré.
 *
 * @param {string}  name     Nom complet (obligatoire)
 * @param {?string} email    Email (optionnel)
 * @param {?string} phone    Téléphone (optionnel)
 * @param {?string} address  Adresse postale (optionnel — n'est jamais
 *                           demandé proactivement par l'assistant vocal)
 */
async function createPatient(name, email, phone, address) {
  const [rows] = await db.query(
    `INSERT INTO patient (name, email, phone, address, created_at, updated_at)
     VALUES (?, ?, ?, ?, NOW(), NOW())`,
    [name, email || null, phone || null, address || null]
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
    `SELECT id, name, email, phone, address, created_at, updated_at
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
    `SELECT id, name, email, phone, address, created_at, updated_at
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
 *   { "email": "nouveau@mail.fr", "phone": "+33612345678",
 *     "address": "12 rue de la Paix, Sfax" }
 *
 * Seuls les champs explicitement fournis (différents de undefined) sont
 * modifiés. Passer une chaîne vide ("") vide effectivement la valeur en BD.
 * Le champ `address` n'est JAMAIS demandé proactivement par l'assistant
 * vocal — il est uniquement mis à jour si le patient le mentionne lui-même.
 */
async function updatePatient(id, { name, email, phone, address }) {
  const fields = [];
  const values = [];

  if (name    !== undefined) { fields.push('name = ?');    values.push(name);    }
  if (email   !== undefined) { fields.push('email = ?');   values.push(email);   }
  if (phone   !== undefined) { fields.push('phone = ?');   values.push(phone);   }
  if (address !== undefined) { fields.push('address = ?'); values.push(address); }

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
 * L'adresse n'est PAS un paramètre car ce helper est invoqué automatiquement
 * lors de la création de RDV — l'adresse ne doit être renseignée que via
 * un appel explicite à modifier_patient/creer_patient depuis le LLM.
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

  // Patient nouveau : création (sans adresse — ce helper ne la collecte pas)
  const id = await createPatient(name, email, phone, null);
  return { id, name, phone, email, address: null };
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