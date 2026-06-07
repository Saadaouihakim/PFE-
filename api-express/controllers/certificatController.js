const db = require('../db');

const CERT_SELECT = `
  SELECT c.id,
         c.patient_id    AS patientId,
         c.doctor_id     AS doctorId,
         DATE_FORMAT(c.date, '%Y-%m-%d') AS date,
         c.purpose,
         c.notes,
         c.created_at    AS createdAt,
         p.name          AS patientName,
         p.email         AS patientEmail,
         p.phone         AS patientPhone,
         d.name          AS doctorName,
         d.specialty     AS doctorSpecialty
  FROM certificats c
  LEFT JOIN patient p ON p.id = c.patient_id
  LEFT JOIN doctor  d ON d.id = c.doctor_id
`;

const getCertificatsByPatient = async (patientId) => {
  const [rows] = await db.query(
    `${CERT_SELECT} WHERE c.patient_id = ? ORDER BY c.date DESC`,
    [patientId]
  );
  return rows;
};

const getCertificatById = async (id) => {
  const [[row]] = await db.query(`${CERT_SELECT} WHERE c.id = ?`, [id]);
  return row || null;
};

const createCertificat = async ({ patientId, doctorId, date, purpose, notes }) => {
  if (!patientId || !doctorId || !date || !purpose) {
    throw new Error('patientId, doctorId, date, purpose sont requis');
  }
  const [result] = await db.query(
    `INSERT INTO certificats (patient_id, doctor_id, date, purpose, notes)
     VALUES (?, ?, ?, ?, ?)`,
    [patientId, doctorId, date, purpose, notes || null]
  );
  return getCertificatById(result.insertId);
};

const deleteCertificat = async (id) => {
  const [result] = await db.query(`DELETE FROM certificats WHERE id = ?`, [id]);
  return result.affectedRows > 0;
};

module.exports = { getCertificatsByPatient, getCertificatById, createCertificat, deleteCertificat };
