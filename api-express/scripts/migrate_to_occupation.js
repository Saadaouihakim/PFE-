// scripts/migrate_to_occupation.js
require('dotenv').config();
const db = require('../db');

async function migrate() {
  console.log('[MIGRATION] === Début migration vers occupation ===\n');

  // 1. Récupérer tous les RDV non annulés
  const [rdvs] = await db.query(
    `SELECT id, doctor_id, date, time, google_event_id, raw_patient_name, reason
     FROM appointments 
     WHERE status != 'cancelled' OR status IS NULL`
  );

  console.log(`[MIGRATION] ${rdvs.length} RDV à migrer...\n`);

  let success = 0;
  let skipped = 0;

  for (const rdv of rdvs) {
    const heureDebut = rdv.time.toString().substring(0, 8);

    // Calcul heure fin = début + 30 min
    const [h, m] = heureDebut.split(':').map(Number);
    const totalMin = h * 60 + m + 30;
    const hhFin = String(Math.floor(totalMin / 60)).padStart(2, '0');
    const mmFin = String(totalMin % 60).padStart(2, '0');
    const heureFin = `${hhFin}:${mmFin}:00`;

    const dateStr = rdv.date instanceof Date 
      ? rdv.date.toISOString().split('T')[0]
      : rdv.date;

    try {
      await db.query(
        `INSERT INTO occupation 
         (doctor_id, date, heure_debut, heure_fin, type, source, 
          google_event_id, appointment_id, notes)
         VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)`,
        [
          rdv.doctor_id,
          dateStr,
          heureDebut,
          heureFin,
          'rdv',
          rdv.google_event_id ? 'google_calendar' : 'mysql',
          rdv.google_event_id || null,
          rdv.id,
          `Migré : ${rdv.raw_patient_name || 'N/A'} - ${rdv.reason || 'consultation'}`,
        ]
      );
      success++;
      console.log(`[MIGRATION] ? RDV #${rdv.id} — ${dateStr} ${heureDebut}`);
    } catch (e) {
      if (e.code === 'ER_DUP_ENTRY') {
        skipped++;
        console.log(`[MIGRATION] ? RDV #${rdv.id} déjà migré (skip)`);
      } else {
        console.warn(`[MIGRATION] ? RDV #${rdv.id} : ${e.message}`);
      }
    }
  }

  console.log(`\n[MIGRATION] === Terminé ===`);
  console.log(`[MIGRATION] Succès : ${success}`);
  console.log(`[MIGRATION] Ignorés : ${skipped}`);
  console.log(`[MIGRATION] Total traité : ${rdvs.length}`);

  process.exit(0);
}

migrate().catch(err => {
  console.error('[MIGRATION] Erreur fatale :', err);
  process.exit(1);
});
