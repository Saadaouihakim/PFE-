const express = require('express');
const router  = express.Router();
const db      = require('../db');

const { getDoctors, getDoctorById, updateDoctor, getDoctorsForLLM }  = require('../controllers/doctorController');
const { createPatient, findOrCreatePatient }                          = require('../controllers/patientController');
const { createAppointment, createAppointmentWithCalendar }            = require('../controllers/appointmentController');
const { getCreneauxLibres, getDisponibilite, upsertDisponibilite }    = require('../controllers/occupationController')
const { insertLog, getRecentLogs }                                    = require('../controllers/syncLogController');
const { analyzeWithMistral }                                          = require('../controllers/mistralController');
const { syncDisponibilites }                                          = require('../services/syncCalendar');

// ══════════════════════════════════════════════════════
// HEALTH CHECK
// ══════════════════════════════════════════════════════
router.get('/health', async (req, res) => {
  try {
    await db.query('SELECT 1');
    res.json({
      status:    'ok',
      mysql:     'connecté',
      timezone:  process.env.CABINET_TIMEZONE || 'Europe/Paris',
      timestamp: new Date().toISOString(),
    });
  } catch (err) {
    res.status(500).json({ status: 'error', mysql: err.message });
  }
});

// ══════════════════════════════════════════════════════
// DOCTORS
// ══════════════════════════════════════════════════════

// Liste de tous les médecins
router.get('/doctors', async (req, res) => {
  try {
    res.json(await getDoctors());
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

/**
 * GET /api/doctors/context
 * Retourne les médecins formatés pour le LLM (Python ou mistralController).
 * Appelé par api_client.py au démarrage pour synchroniser les noms.
 *
 * Réponse : { "context": "id=1 | Dr Dupont | spécialité : chirurgie\n..." }
 */
router.get('/doctors/context', async (req, res) => {
  try {
    const context = await getDoctorsForLLM();
    res.json({ context });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// Un médecin par ID
router.get('/doctors/:id', async (req, res) => {
  try {
    const doctor = await getDoctorById(req.params.id);
    if (!doctor) return res.status(404).json({ error: 'Médecin introuvable' });
    res.json(doctor);
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

/**
 * PUT /api/doctors/:id
 * Renomme un médecin et/ou met à jour sa spécialité.
 *
 * Usage : aligner "Doctor A" (Google Calendar) avec "Dr Dupont" (scenarios.csv).
 *
 * Body : { "name": "Dr Dupont", "specialty": "chirurgie, implantologie" }
 */
router.put('/doctors/:id', async (req, res) => {
  try {
    const { name, specialty, email, phone } = req.body;
    const updated = await updateDoctor(req.params.id, { name, specialty, email, phone });
    if (!updated) {
      return res.status(404).json({ error: 'Médecin introuvable ou aucun champ modifié' });
    }
    console.log(`[DOCTORS] Mis à jour id=${req.params.id} → ${name || '(nom inchangé)'}`);
    res.json({ success: true, doctor: updated });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// ══════════════════════════════════════════════════════
// PATIENTS
// ══════════════════════════════════════════════════════

const {
  getAllPatients,
  getPatientById,
  findPatientByPhone,
  findPatientByName,
  updatePatient,
  deletePatient,
} = require('../controllers/patientController');

// POST — créer un patient
router.post('/patients', async (req, res) => {
  try {
    const { name, email, phone } = req.body;
    if (!name) return res.status(400).json({ error: 'name est requis' });
    const id = await createPatient(name, email, phone);
    res.json({ id: id });           // ✅ "id" au lieu de "patientId"
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// GET — chercher par téléphone  ← ROUTE MANQUANTE AJOUTÉE
// ⚠️ DOIT être avant /patients/:id sinon Express confond "phone" avec un :id
router.get('/patients/phone/:phone', async (req, res) => {
  try {
    const patient = await findPatientByPhone(req.params.phone);
    if (!patient) return res.status(404).json({ error: 'Patient introuvable' });
    res.json(patient);
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// GET — tous les patients
router.get('/patients', async (req, res) => {
  try {
    const limit = parseInt(req.query.limit) || 100;
    res.json(await getAllPatients(limit));
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// GET — patient par ID
router.get('/patients/:id', async (req, res) => {
  try {
    const patient = await getPatientById(req.params.id);
    if (!patient) return res.status(404).json({ error: 'Patient introuvable' });
    res.json(patient);
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// PUT — modifier un patient
router.put('/patients/:id', async (req, res) => {
  try {
    const { name, email, phone } = req.body;
    const updated = await updatePatient(req.params.id, { name, email, phone });
    if (!updated) return res.status(404).json({ error: 'Patient introuvable' });
    res.json({ success: true, patient: updated });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// DELETE — supprimer un patient
router.delete('/patients/:id', async (req, res) => {
  try {
    const deleted = await deletePatient(req.params.id);
    if (!deleted) return res.status(404).json({ error: 'Patient introuvable' });
    res.json({ success: true });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});
// ══════════════════════════════════════════════════════
// DISPONIBILITÉS
// ══════════════════════════════════════════════════════

/**
 * GET /api/disponibilites?doctor_id=1&date=2026-04-15
 * Retourne les créneaux libres de 30 min pour un médecin à une date.
 */
router.get('/disponibilites', getCreneauxLibres);

/**
 * GET /api/disponibilite/:doctorId/:date
 * Retourne les plages horaires brutes (table disponibilite).
 */
router.get('/disponibilite/:doctorId/:date', async (req, res) => {
  try {
    res.json(await getDisponibilite(req.params.doctorId, req.params.date));
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

/**
 * POST /api/syncDisponibilite
 * Enregistre les horaires de travail d'un médecin pour un jour.
 *
 * À appeler une fois par médecin par jour pour initialiser la table disponibilite.
 * Body : { "doctorId": 1, "jour": "Lundi", "heureDebut": "09:00:00", "heureFin": "18:00:00" }
 */
router.post('/syncDisponibilite', async (req, res) => {
  try {
    const { doctorId, jour, heureDebut, heureFin } = req.body;
    if (!doctorId || !jour || !heureDebut || !heureFin) {
      return res.status(400).json({
        error: 'doctorId, jour, heureDebut, heureFin sont requis',
      });
    }
    await upsertDisponibilite(doctorId, jour, heureDebut, heureFin);
    res.json({ success: true });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// ══════════════════════════════════════════════════════
// APPOINTMENTS
// ══════════════════════════════════════════════════════

/**
 * POST /api/appointments
 * Crée un RDV simple dans MySQL (sans Google Calendar).
 * Body : { "patientId", "doctorId", "date", "time", "reason" }
 */
router.post('/appointments', async (req, res) => {
  try {
    const { patientId, doctorId, date, time, reason } = req.body;
    if (!patientId || !doctorId || !date || !time) {
      return res.status(400).json({ error: 'patientId, doctorId, date, time requis' });
    }
    const id = await createAppointment(patientId, doctorId, date, time, reason);
    res.json({ appointmentId: id });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

/**
 * POST /api/rdv/creer
 * Point d'entrée principal appelé par Python (api_client.py).
 *
 * Flux :
 *   1. Vérifie que le médecin existe
 *   2. Vérifie que le créneau est libre
 *   3. findOrCreatePatient → lie le RDV à la table patient
 *   4. Crée l'événement Google Calendar (avec CABINET_TZ)
 *   5. Insert MySQL appointments avec patient_id
 *   6. Log dans sync_log
 *
 * Body : { "doctor_id", "date", "heure", "nom_patient", "telephone", "reason" }
 *
 * Erreur 409 si créneau déjà pris (double réservation impossible).
 */
router.post('/rdv/creer', async (req, res) => {
  try {
    const { doctor_id, date, heure, nom_patient, telephone, reason } = req.body;

    if (!doctor_id || !date || !heure || !nom_patient) {
      return res.status(400).json({
        error: 'Champs obligatoires : doctor_id, date, heure, nom_patient',
      });
    }

    const result = await createAppointmentWithCalendar(
      doctor_id, date, heure, nom_patient, telephone, reason
    );
    res.json(result);

  } catch (err) {
    console.error('[ROUTE /rdv/creer] :', err.message);
    const status = err.message.includes('déjà occupé') ? 409 : 500;
    res.status(status).json({ error: err.message });
  }
});

// ══════════════════════════════════════════════════════
// MISTRAL — analyse d'intention
// ══════════════════════════════════════════════════════

/**
 * POST /api/mistral
 * Analyse une transcription avec Mistral via Ollama.
 * Injecte automatiquement la liste des médecins réels depuis MySQL dans le prompt.
 *
 * Body : {
 *   "transcription": "je voudrais un rendez-vous demain",
 *   "history": [{ "role": "user", "content": "..." }, ...]   // optionnel, multi-tour
 * }
 *
 * Réponse : { "result": { intention, doctor_id, doctor_name, date_souhaitee, ... } }
 */
router.post('/mistral', async (req, res) => {
  const { transcription, history } = req.body;

  if (!transcription) {
    return res.status(400).json({ error: 'Champ transcription manquant' });
  }

  try {
    const result = await analyzeWithMistral(transcription, history || []);
    res.json({ result });
  } catch (err) {
    console.error('[ROUTE /mistral] :', err.message);
    res.status(500).json({ error: 'Mistral indisponible : ' + err.message });
  }
});

// ══════════════════════════════════════════════════════
// SYNC GOOGLE CALENDAR — déclenchement manuel
// ══════════════════════════════════════════════════════

/**
 * POST /api/sync
 * Déclenche manuellement la synchronisation Google Calendar → MySQL.
 * La sync automatique tourne déjà en cron toutes les 15 minutes.
 */
router.post('/sync', async (req, res) => {
  try {
    await syncDisponibilites();
    res.json({ success: true, message: 'Synchronisation Google Calendar terminée' });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// ══════════════════════════════════════════════════════
// SYNC LOGS
// ══════════════════════════════════════════════════════

/**
 * GET /api/logs?limit=20
 * Retourne les derniers logs de synchronisation et de création de RDV.
 */
router.get('/logs', async (req, res) => {
  try {
    const limit = parseInt(req.query.limit) || 20;
    res.json(await getRecentLogs(limit));
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

module.exports = router;
