const db = require('../db');

// Colonnes autorisées — whitelist pour éviter toute injection SQL
const COLUMNS = new Set([
  // varchar / text
  'nom_cabinet', 'adresse_cabinet', 'telephone_cabinet', 'email_cabinet',
  'politique_douleur_externe', 'politique_douleur_interne',
  'politique_retard', 'politique_annulation', 'plateforme_rdv',
  'dossier_informatique', 'adresse_envoi_radios',
  // float
  'scanner_tarif',
  // boolean
  'praticien_referent', 'urgence_acceptation_externe', 'actes_esthetiques',
  'scanner_present', 'protheses_amovibles', 'protheses_fixes',
  'paro_chirurgicale', 'prise_rdv_en_ligne', 'envoi_radios',
  'paiement_differe', 'acceptation_enfants_mineurs',
  // json
  'jours_ouverture', 'horaires_ouverture', 'jours_secretaire',
  'horaires_secretaire', 'praticiens', 'liste_specialites',
  'mode_paiement_acceptes',
]);

const BOOL_COLS = new Set([
  'praticien_referent', 'urgence_acceptation_externe', 'actes_esthetiques',
  'scanner_present', 'protheses_amovibles', 'protheses_fixes',
  'paro_chirurgicale', 'prise_rdv_en_ligne', 'envoi_radios',
  'paiement_differe', 'acceptation_enfants_mineurs',
]);

// MySQL retourne les colonnes JSON déjà parsées par mysql2 >= 3
// et les TINYINT comme 0/1 — on normalise ici.
const normalize = (row) => {
  if (!row) return null;
  const out = { ...row };
  for (const col of BOOL_COLS) {
    if (col in out) out[col] = out[col] === 1 || out[col] === true;
  }
  return out;
};

// ── API publique ───────────────────────────────────────────

const getAll = async () => {
  const [[row]] = await db.query(
    `SELECT * FROM cabinet_settings WHERE id = 1 LIMIT 1`
  );
  return normalize(row) || null;
};

const get = async (cle) => {
  if (!COLUMNS.has(cle)) return null;
  const [[row]] = await db.query(
    // nom de colonne validé par whitelist — interpolation sûre
    `SELECT \`${cle}\` AS valeur FROM cabinet_settings WHERE id = 1 LIMIT 1`
  );
  if (!row) return null;
  let val = row.valeur;
  if (BOOL_COLS.has(cle)) val = val === 1 || val === true;
  return val;
};

const set = async (cle, valeur) => {
  if (!COLUMNS.has(cle)) throw new Error(`Colonne inconnue : "${cle}"`);

  // Sérialiser les JSON si l'appelant passe un objet/tableau
  const toStore = (typeof valeur === 'object' && valeur !== null)
    ? JSON.stringify(valeur)
    : valeur;

  await db.query(
    `UPDATE cabinet_settings SET \`${cle}\` = ? WHERE id = 1`,
    [toStore]
  );
  return get(cle);
};

const bulkSet = async (entries) => {
  const keys = Object.keys(entries).filter(k => COLUMNS.has(k));
  if (!keys.length) throw new Error('Aucune colonne valide dans le body');

  const setClauses = keys.map(k => `\`${k}\` = ?`).join(', ');
  const values = keys.map(k => {
    const v = entries[k];
    return (typeof v === 'object' && v !== null) ? JSON.stringify(v) : v;
  });

  await db.query(
    `UPDATE cabinet_settings SET ${setClauses} WHERE id = 1`,
    values
  );
  return getAll();
};

module.exports = { get, set, getAll, bulkSet, COLUMNS, BOOL_COLS };
