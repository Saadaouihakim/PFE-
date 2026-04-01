const db = require('../db');

async function createPatient(name, email, phone) {
  const [rows] = await db.query(
    `INSERT INTO patient (name, email, phone, created_at, updated_at)
     VALUES (?, ?, ?, NOW(), NOW())`,
    [name, email || null, phone || null]
  );
  return rows.insertId;
}

async function findPatientByPhone(phone) {
  const [[row]] = await db.query(
    'SELECT * FROM patient WHERE phone = ? LIMIT 1',
    [phone]
  );
  return row || null;
}

async function findOrCreatePatient(name, phone, email) {
  let patient = await findPatientByPhone(phone);
  if (!patient) {
    const id = await createPatient(name, email, phone);
    patient = { id, name, phone, email };
  }
  return patient;
}

module.exports = { createPatient, findPatientByPhone, findOrCreatePatient };
