const db = require('../db');

async function getDoctors() {
  const [rows] = await db.query(
    'SELECT id, name, email, phone, specialty, google_calendar_id FROM doctor'
  );
  return rows;
}

async function getDoctorById(id) {
  const [[row]] = await db.query(
    'SELECT id, name, email, phone, specialty, google_calendar_id FROM doctor WHERE id = ?',
    [id]
  );
  return row;
}

module.exports = { getDoctors, getDoctorById };
