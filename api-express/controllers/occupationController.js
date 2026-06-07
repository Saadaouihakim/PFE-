// backend/controllers/occupationController.js
// ═══════════════════════════════════════════════════════════════════════
// Gestion des occupations (créneaux occupés) et disponibilités
// ═══════════════════════════════════════════════════════════════════════
//
// ⚠️ IMPORTANT : ce fichier contient uniquement les fonctions liées aux
// nouveaux outils LLM (modification / annulation de RDV).
//
// Si tu as déjà un occupationController.js, conserve toutes ses fonctions
// existantes (getCreneauxLibres, getDisponibilite, upsertDisponibilite,
// creerOccupation, etc.) et applique uniquement les changements suivants :
//
//   1. Modifie la signature de `isCreneauLibre` pour accepter un 4ème
//      paramètre `excludeAppointmentId` (voir ci-dessous).
//   2. Ajoute la fonction `libererOccupation` si elle n'existe pas.
//   3. Ajoute ces deux fonctions au module.exports.
//
// Les fonctions existantes ne sont PAS reproduites ici pour éviter de
// les écraser. Le code ci-dessous est à intégrer / fusionner.
// ═══════════════════════════════════════════════════════════════════════

const db = require('../db');

/**
 * Vérifie si un créneau est libre pour un médecin à une date/heure donnée.
 *
 * @param {number} doctorId
 * @param {string} date   Format YYYY-MM-DD
 * @param {string} heure  Format HH:MM:SS
 * @param {?number} excludeAppointmentId  ID de RDV à exclure de la vérification
 *                                        (utile lors d'une modification : on ne
 *                                        veut pas considérer le RDV en cours
 *                                        de modification comme un conflit avec
 *                                        lui-même).
 * @returns {Promise<boolean>}
 */
async function isCreneauLibre(doctorId, date, heure, excludeAppointmentId = null) {
  let sql = `
    SELECT 1
      FROM occupation
     WHERE doctor_id  = ?
       AND date       = ?
       AND heure_debut <= ?
       AND heure_fin  >  ?
  `;
  const params = [doctorId, date, heure, heure];

  if (excludeAppointmentId) {
    sql += ' AND (appointment_id IS NULL OR appointment_id != ?)';
    params.push(excludeAppointmentId);
  }

  sql += ' LIMIT 1';

  const [rows] = await db.query(sql, params);
  return rows.length === 0;
}

/**
 * Libère un créneau en supprimant la ligne d'occupation correspondante.
 * Appelée lors de l'annulation d'un RDV.
 *
 * @param {number} occupationId
 * @returns {Promise<boolean>}  true si une ligne a été supprimée
 */
async function libererOccupation(occupationId) {
  const [result] = await db.query(
    `DELETE FROM occupation WHERE id = ?`,
    [occupationId]
  );
  return result.affectedRows > 0;
}

// ⚠️ Conserve tes exports existants et ajoute les deux ci-dessous :
module.exports = {
  // ... tes exports existants (creerOccupation, getCreneauxLibres, etc.) ...
  isCreneauLibre,      // ← signature mise à jour
  libererOccupation,   // ← nouvelle fonction
};