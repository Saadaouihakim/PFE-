const db = require('../db');

async function insertLog(action, appointmentId, googleEventId, status, message) {
  await db.query(
    `INSERT INTO sync_log
     (action, appointment_id, google_event_id, status, message, created_at)
     VALUES (?, ?, ?, ?, ?, NOW())`,
    [action, appointmentId || null, googleEventId || null, status, message || null]
  );
}

async function getRecentLogs(limit = 20) {
  const [rows] = await db.query(
    'SELECT * FROM sync_log ORDER BY created_at DESC LIMIT ?',
    [limit]
  );
  return rows;
}

module.exports = { insertLog, getRecentLogs };
