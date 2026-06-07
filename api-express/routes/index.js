// backend/routes/index.js
// ═══════════════════════════════════════════════════════════════════════
// Routes principales de l'API Express du cabinet dentaire
// ═══════════════════════════════════════════════════════════════════════

const express = require('express');
const router  = express.Router();
const db      = require('../db');

const { getDoctors, getDoctorById, updateDoctor, getDoctorsForLLM } = require('../controllers/doctorController');
const { createPatient, findOrCreatePatient }                        = require('../controllers/patientController');
const {
  createAppointment,
  createAppointmentWithCalendar,
  updateAppointment,        // 🆕
  cancelAppointment,        // 🆕
  getActiveAppointmentsByPatient, // 🆕
}                                                                   = require('../controllers/appointmentController');
const { getCreneauxLibres, getDisponibilite, upsertDisponibilite }  = require('../controllers/occupationController');
const { insertLog, getRecentLogs }                                  = require('../controllers/syncLogController');
const { analyzeWithMistral }                                        = require('../controllers/mistralController');
const { syncDisponibilites }                                        = require('../services/syncCalendar');

// 🆕 Cabinet config
const configCtrl = require('../controllers/cabinetConfigController');

// 🆕 Conversations
const {
  getAllConversations,
  getConversationById,
  getConversationsByPatient,
  saveFullConversation,
} = require('../controllers/conversationController');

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

router.get('/doctors', async (req, res) => {
  try {
    res.json(await getDoctors());
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

router.get('/doctors/context', async (req, res) => {
  try {
    const context = await getDoctorsForLLM();
    res.json({ context });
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

router.post('/patients', async (req, res) => {
  try {
    const { name, email, phone, address } = req.body;
    if (!name) return res.status(400).json({ error: 'name est requis' });
    const id = await createPatient(name, email, phone, address);
    res.json({ id: id });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// ⚠️ Avant /patients/:id sinon Express prend "phone" pour un :id
router.get('/patients/phone/:phone', async (req, res) => {
  try {
    const patient = await findPatientByPhone(req.params.phone);
    if (!patient) return res.status(404).json({ error: 'Patient introuvable' });
    res.json(patient);
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

router.get('/patients', async (req, res) => {
  try {
    const limit = parseInt(req.query.limit) || 100;
    res.json(await getAllPatients(limit));
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

router.get('/patients/:id', async (req, res) => {
  try {
    const patient = await getPatientById(req.params.id);
    if (!patient) return res.status(404).json({ error: 'Patient introuvable' });
    res.json(patient);
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

router.put('/patients/:id', async (req, res) => {
  try {
    const { name, email, phone, address } = req.body;
    const updated = await updatePatient(req.params.id, { name, email, phone, address });
    if (!updated) return res.status(404).json({ error: 'Patient introuvable' });
    res.json({ success: true, patient: updated });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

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

// ─── 🆕 Modification / Annulation / Lecture de RDV ────────────────────

/**
 * PUT /api/appointments/:id
 * Modifie un RDV existant (date, heure et/ou motif).
 * Body : { "date"?: "YYYY-MM-DD", "time"?: "HH:MM:SS", "reason"?: "..." }
 */
router.put('/appointments/:id', async (req, res) => {
  try {
    const id = parseInt(req.params.id, 10);
    if (!Number.isInteger(id) || id <= 0) {
      return res.status(400).json({ success: false, message: 'ID de RDV invalide' });
    }

    const { date, time, reason } = req.body || {};
    if (!date && !time && !reason) {
      return res.status(400).json({
        success: false,
        message: 'Aucun champ à modifier (date, time ou reason requis)',
      });
    }

    const result = await updateAppointment(id, { date, time, reason });
    const status = result.success
      ? 200
      : (result.error_code === 'NOT_FOUND' ? 404
        : result.error_code === 'SLOT_BUSY' ? 409
        : 400);
    res.status(status).json(result);
  } catch (err) {
    console.error('[ROUTE PUT /appointments/:id] :', err.message);
    res.status(500).json({ success: false, message: err.message });
  }
});

/**
 * PATCH /api/appointments/:id/cancel
 * Annule un RDV existant.
 */
router.patch('/appointments/:id/cancel', async (req, res) => {
  try {
    const id = parseInt(req.params.id, 10);
    if (!Number.isInteger(id) || id <= 0) {
      return res.status(400).json({ success: false, message: 'ID de RDV invalide' });
    }

    const result = await cancelAppointment(id);
    const status = result.success
      ? 200
      : (result.error_code === 'NOT_FOUND' ? 404 : 400);
    res.status(status).json(result);
  } catch (err) {
    console.error('[ROUTE PATCH /appointments/:id/cancel] :', err.message);
    res.status(500).json({ success: false, message: err.message });
  }
});

/**
 * GET /api/appointments/patient/:patientId
 * Retourne les RDV actifs (futurs et non annulés) d'un patient.
 * Indispensable au LLM pour identifier le RDV à modifier/annuler.
 */
router.get('/appointments/patient/:patientId', async (req, res) => {
  try {
    const patientId = parseInt(req.params.patientId, 10);
    const rdvs = await getActiveAppointmentsByPatient(patientId);
    res.json(rdvs);
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// ══════════════════════════════════════════════════════
// CABINET CONFIG (🆕 — brancher le contrôleur existant)
// ══════════════════════════════════════════════════════

router.get('/config',          configCtrl.getAll);
router.get('/config/:cle',     configCtrl.getOne);
router.put('/config/:cle',     configCtrl.updateOne);
router.post('/config/bulk',    configCtrl.bulk);

// ══════════════════════════════════════════════════════
// CONVERSATIONS (🆕)
// ══════════════════════════════════════════════════════

/**
 * POST /api/conversations/save
 * Enregistrement batch d'une conversation complète + ses messages.
 * Appelé par le pipeline Python à la fin de chaque appel.
 *
 * Body : {
 *   "phoneNumber":  "+216...",
 *   "patientId":    42,                 // null si patient non identifié
 *   "duration":     185,                // secondes
 *   "summary":      "Demande de RDV",   // optionnel
 *   "recordingUrl": null,               // optionnel
 *   "messages": [
 *     { "role": "assistant", "content": "Bonjour, comment puis-je vous aider ?" },
 *     { "role": "user",      "content": "Je voudrais un rendez-vous." },
 *     ...
 *   ]
 * }
 */
router.post('/conversations/save', async (req, res) => {
  try {
    const result = await saveFullConversation(req.body || {});
    res.status(201).json({ success: true, ...result });
  } catch (err) {
    console.error('[ROUTE POST /conversations/save] :', err.message);
    res.status(500).json({ success: false, message: err.message });
  }
});

router.get('/conversations', async (req, res) => {
  try {
    const limit = parseInt(req.query.limit) || 50;
    res.json(await getAllConversations(limit));
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

router.get('/conversations/:id', async (req, res) => {
  try {
    const conv = await getConversationById(req.params.id);
    if (!conv) return res.status(404).json({ error: 'Conversation introuvable' });
    res.json(conv);
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

router.get('/conversations/patient/:patientId', async (req, res) => {
  try {
    res.json(await getConversationsByPatient(req.params.patientId));
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// ══════════════════════════════════════════════════════
// MISTRAL — analyse d'intention
// ══════════════════════════════════════════════════════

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
// SYNC GOOGLE CALENDAR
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