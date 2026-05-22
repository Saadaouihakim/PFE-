require('dotenv').config();

// Timezone configurable via .env : CABINET_TIMEZONE=Europe/Paris
// Exemples : 'Europe/Paris', 'Africa/Tunis', 'Africa/Casablanca', 'Europe/Brussels'
process.env.TZ = process.env.CABINET_TIMEZONE || 'Europe/Paris';
console.log(`[APP] Timezone : ${process.env.TZ}`);

const express = require('express');
const cron    = require('node-cron');

const { syncDisponibilites } = require('./services/syncCalendar');
const routes                 = require('./routes/index');

const app = express();
app.use(express.json());
app.use('/api', routes);

// Synchronisation Google Calendar toutes les 15 minutes
cron.schedule('*/15 * * * *', async () => {
  console.log('\n[CRON] Synchronisation automatique Google Calendar...');
  await syncDisponibilites();
});

// Synchronisation au démarrage
syncDisponibilites()
  .then(() => console.log('[APP] Sync initiale terminée'))
  .catch(err => console.error('[APP] Erreur sync initiale :', err.message));

const PORT = process.env.PORT || 3000;
app.listen(PORT, () => {
  console.log(`\n[APP] ════ API Cabinet Dentaire ════`);
  console.log(`[APP] http://localhost:${PORT}`);
  console.log(`[APP] Timezone : ${process.env.TZ}`);
  console.log(`\n[APP] Endpoints :`);
  console.log(`  GET  /api/health`);
  console.log(`  GET  /api/doctors`);
  console.log(`  GET  /api/doctors/context`);
  console.log(`  GET  /api/doctors/:id`);
  console.log(`  PUT  /api/doctors/:id`);
  console.log(`  POST /api/patients`);
  console.log(`  GET  /api/disponibilites?doctor_id=&date=`);
  console.log(`  GET  /api/disponibilite/:doctorId/:date`);
  console.log(`  POST /api/syncDisponibilite`);
  console.log(`  POST /api/rdv/creer`);
  console.log(`  POST /api/appointments`);
  console.log(`  POST /api/mistral`);
  console.log(`  POST /api/sync`);
  console.log(`  GET  /api/logs`);
});
