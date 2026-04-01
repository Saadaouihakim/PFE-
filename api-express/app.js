require('dotenv').config({ path: '/home/saadaoui/PFE/api-express/.env' });
console.log('DB_USER:', process.env.DB_USER);
const express = require('express');
const cron    = require('node-cron');
const { syncDisponibilites } = require('./services/syncCalendar');
const routes  = require('./routes/index');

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

app.listen(process.env.PORT || 3000, () => {
  console.log(`\n[APP] ════ API Cabinet Dentaire démarrée ════`);
  console.log(`[APP] http://localhost:${process.env.PORT || 3001}`);
  console.log(`[APP] Endpoints disponibles :`);
  console.log(`      GET  /api/health`);
  console.log(`      GET  /api/doctors`);
  console.log(`      GET  /api/doctors/:id`);
  console.log(`      POST /api/patients`);
  console.log(`      GET  /api/disponibilites?doctor_id=1&date=YYYY-MM-DD`);
  console.log(`      GET  /api/disponibilite/:doctorId/:date`);
  console.log(`      POST /api/syncDisponibilite`);
  console.log(`      POST /api/appointments`);
  console.log(`      POST /api/rdv/creer`);
  console.log(`      POST /api/mistral`);
  console.log(`      POST /api/sync`);
  console.log(`      GET  /api/logs`);
});
