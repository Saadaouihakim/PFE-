const db = require('../db');

/**
 * Insère une ligne dans sync_log.
 * Utilisé par appointmentController et syncCalendar pour tracer toutes les actions.
 */
async function insertLog(action, appointmentId, googleEventId, status, message) {
  await db.query(
    `INSERT INTO sync_log
     (action, appointment_id, google_event_id, status, message, created_at)
     VALUES (?, ?, ?, ?, ?, NOW())`,
    [
      action,
      appointmentId  || null,
      googleEventId  || null,
      status,
      message        || null,
    ]
  );
}

/**
 * Retourne les N derniers logs de synchronisation.
 * GET /api/logs?limit=20
 */
async function getRecentLogs(limit = 20) {
  const [rows] = await db.query(
    `SELECT * FROM sync_log ORDER BY created_at DESC LIMIT ?`,
    [limit]
  );
  return rows;
}

module.exports = { insertLog, getRecentLogs };
