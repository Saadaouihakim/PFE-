const express = require('express');
const router  = express.Router();
const db      = require('../db');

const { getDoctors, getDoctorById }                        = require('../controllers/doctorController');
const { createPatient, findOrCreatePatient }               = require('../controllers/patientController');
const { createAppointment, createAppointmentWithCalendar } = require('../controllers/appointmentController');
const { getCreneauxLibres, getDisponibilite, upsertDisponibilite } = require('../controllers/disponibiliteController');
const { insertLog, getRecentLogs }                         = require('../controllers/syncLogController');
const { analyzeWithMistral }                               = require('../controllers/mistralController');
const { syncDisponibilites }                               = require('../services/syncCalendar');

// ══════════════════════════════════════════════════════
// HEALTH CHECK
// ══════════════════════════════════════════════════════
router.get('/health', async (req, res) => {
  try {
    await db.query('SELECT 1');
    res.json({ status: 'ok', mysql: 'connecté', timestamp: new Date().toISOString() });
  } catch (err) {
    res.status(500).json({ status: 'error', mysql: err.message });
  }
});

// ══════════════════════════════════════════════════════
// DOCTORS
// ══════════════════════════════════════════════════════
router.get('/doctors', async (req, res) => {
  try {
    res.json(await getDoctors());
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

router.get('/doctors/:id', async (req, res) => {
  try {
    const doctor = await getDoctorById(req.params.id);
    if (!doctor) return res.status(404).json({ error: 'Médecin introuvable' });
    res.json(doctor);
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// ══════════════════════════════════════════════════════
// PATIENTS
// ══════════════════════════════════════════════════════
router.post('/patients', async (req, res) => {
  try {
    const { name, email, phone } = req.body;
    if (!name) return res.status(400).json({ error: 'name requis' });
    const id = await createPatient(name, email, phone);
    res.json({ patientId: id });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// ══════════════════════════════════════════════════════
// DISPONIBILITES
// ══════════════════════════════════════════════════════
router.get('/disponibilites', getCreneauxLibres);

router.get('/disponibilite/:doctorId/:date', async (req, res) => {
  try {
    res.json(await getDisponibilite(req.params.doctorId, req.params.date));
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

router.post('/syncDisponibilite', async (req, res) => {
  try {
    const { doctorId, jour, heureDebut, heureFin } = req.body;
    if (!doctorId || !jour || !heureDebut || !heureFin) {
      return res.status(400).json({ error: 'doctorId, jour, heureDebut, heureFin requis' });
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

// POST /api/rdv/creer — utilisé par n8n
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
    res.status(500).json({ error: err.message });
  }
});

// ══════════════════════════════════════════════════════
// MISTRAL — pont entre n8n Cloud et Ollama local
// ══════════════════════════════════════════════════════
router.post('/mistral', async (req, res) => {
  const { transcription } = req.body;
  if (!transcription) {
    return res.status(400).json({ error: 'Champ transcription manquant' });
  }
  try {
    const result = await analyzeWithMistral(transcription);
    res.json({ result });
  } catch (err) {
    console.error('[ROUTE /mistral] :', err.message);
    res.status(500).json({ error: 'Mistral indisponible : ' + err.message });
  }
});

// ══════════════════════════════════════════════════════
// SYNC GOOGLE CALENDAR — déclencher manuellement
// ══════════════════════════════════════════════════════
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
router.get('/logs', async (req, res) => {
  try {
    const limit = parseInt(req.query.limit) || 20;
    res.json(await getRecentLogs(limit));
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

module.exports = router;
