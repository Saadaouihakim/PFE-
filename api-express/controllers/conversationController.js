// backend/controllers/conversationController.js
// ═══════════════════════════════════════════════════════════════════════
// Contrôleur des conversations téléphoniques et de leurs messages
// ═══════════════════════════════════════════════════════════════════════

const db = require('../db');

// ─── Conversations ─────────────────────────────────────────────────────

const getAllConversations = async (limit = 50) => {
  const [rows] = await db.query(
    `SELECT c.id,
            c.phone_number                                  AS phoneNumber,
            c.patient_id                                    AS patientId,
            p.name                                          AS patientName,
            c.created_at                                    AS startedAt,
            c.duration,
            c.summary,
            c.recording_url                                 AS recordingUrl,
            COUNT(m.id)                                     AS messageCount,
            MAX(m.created_at)                               AS lastMessageAt,
            IF(c.duration IS NOT NULL, 'completed', 'in_progress') AS status,
            (SELECT content FROM messages
             WHERE conversation_id = c.id
             ORDER BY created_at DESC LIMIT 1)              AS lastMessage
     FROM conversations c
     LEFT JOIN patient  p ON p.id = c.patient_id
     LEFT JOIN messages m ON m.conversation_id = c.id
     GROUP BY c.id
     ORDER BY c.created_at DESC
     LIMIT ?`,
    [limit]
  );
  return rows;
};

const getConversationById = async (id) => {
  const [[conv]] = await db.query(
    `SELECT c.id,
            c.phone_number   AS phoneNumber,
            c.patient_id     AS patientId,
            p.name           AS patientName,
            c.created_at     AS createdAt,
            c.duration,
            c.summary,
            c.recording_url  AS recordingUrl
     FROM conversations c
     LEFT JOIN patient p ON p.id = c.patient_id
     WHERE c.id = ?`,
    [id]
  );
  if (!conv) return null;

  const [messages] = await db.query(
    `SELECT id,
            conversation_id AS conversationId,
            role,
            content,
            created_at      AS createdAt
     FROM messages
     WHERE conversation_id = ?
     ORDER BY created_at ASC`,
    [id]
  );

  return { ...conv, messages };
};

const getConversationsByPatient = async (patientId) => {
  const [rows] = await db.query(
    `SELECT c.id,
            c.phone_number                                  AS phoneNumber,
            c.patient_id                                    AS patientId,
            c.created_at                                    AS startedAt,
            c.duration,
            c.summary,
            c.recording_url                                 AS recordingUrl,
            COUNT(m.id)                                     AS messageCount,
            MAX(m.created_at)                               AS lastMessageAt,
            IF(c.duration IS NOT NULL, 'completed', 'in_progress') AS status,
            (SELECT content FROM messages
             WHERE conversation_id = c.id
             ORDER BY created_at DESC LIMIT 1)              AS lastMessage
     FROM conversations c
     LEFT JOIN messages m ON m.conversation_id = c.id
     WHERE c.patient_id = ?
     GROUP BY c.id
     ORDER BY c.created_at DESC`,
    [patientId]
  );
  return rows;
};

const createConversation = async ({ phoneNumber, patientId = null, summary = null, duration = null, recordingUrl = null }) => {
  const [result] = await db.query(
    `INSERT INTO conversations (phone_number, patient_id, summary, duration, recording_url)
     VALUES (?, ?, ?, ?, ?)`,
    [phoneNumber || null, patientId, summary, duration, recordingUrl]
  );
  return result.insertId;
};

const updateConversation = async (id, { patientId, summary, duration, recordingUrl }) => {
  const fields = [];
  const values = [];

  if (patientId    !== undefined) { fields.push('patient_id = ?');    values.push(patientId); }
  if (summary      !== undefined) { fields.push('summary = ?');       values.push(summary); }
  if (duration     !== undefined) { fields.push('duration = ?');      values.push(duration); }
  if (recordingUrl !== undefined) { fields.push('recording_url = ?'); values.push(recordingUrl); }

  if (!fields.length) return null;
  values.push(id);

  await db.query(`UPDATE conversations SET ${fields.join(', ')} WHERE id = ?`, values);
  return getConversationById(id);
};

const deleteConversation = async (id) => {
  const [result] = await db.query(`DELETE FROM conversations WHERE id = ?`, [id]);
  return result.affectedRows > 0;
};

// ─── Messages ──────────────────────────────────────────────────────────

const getMessages = async (conversationId) => {
  const [rows] = await db.query(
    `SELECT id,
            conversation_id AS conversationId,
            role,
            content,
            created_at      AS createdAt
     FROM messages
     WHERE conversation_id = ?
     ORDER BY created_at ASC`,
    [conversationId]
  );
  return rows;
};

const addMessage = async (conversationId, role, content) => {
  const [result] = await db.query(
    `INSERT INTO messages (conversation_id, role, content) VALUES (?, ?, ?)`,
    [conversationId, role, content]
  );
  const [[msg]] = await db.query(
    `SELECT id,
            conversation_id AS conversationId,
            role, content,
            created_at      AS createdAt
     FROM messages WHERE id = ?`,
    [result.insertId]
  );
  return msg;
};

// ─── 🆕 Enregistrement batch (conversation + messages en transaction) ──

/**
 * Persiste une conversation complète avec tous ses messages en une
 * seule transaction MySQL. Appelé par le pipeline Python à la fin
 * de chaque appel téléphonique.
 *
 * Si une partie échoue, ROLLBACK : soit tout est sauvé, soit rien.
 *
 * @param {object} payload
 * @param {string}  payload.phoneNumber      Numéro de l'appelant
 * @param {?number} payload.patientId        ID patient si identifié
 * @param {?number} payload.duration         Durée de l'appel en secondes
 * @param {?string} payload.summary          Résumé optionnel
 * @param {?string} payload.recordingUrl     URL de l'enregistrement audio
 * @param {Array<{role: string, content: string}>} payload.messages
 * @returns {Promise<{conversationId: number, messageCount: number}>}
 */
const saveFullConversation = async ({
  phoneNumber,
  patientId    = null,
  duration     = null,
  summary      = null,
  recordingUrl = null,
  messages     = [],
}) => {
  if (!Array.isArray(messages) || messages.length === 0) {
    throw new Error('Au moins un message est requis pour enregistrer la conversation');
  }

  const conn = await db.getConnection();
  try {
    await conn.beginTransaction();

    // 1. Créer la conversation
    const [convResult] = await conn.query(
      `INSERT INTO conversations
       (phone_number, patient_id, summary, duration, recording_url, created_at)
       VALUES (?, ?, ?, ?, ?, NOW())`,
      [phoneNumber || null, patientId, summary, duration, recordingUrl]
    );
    const conversationId = convResult.insertId;

    // 2. Insérer tous les messages (bulk INSERT)
    //    On filtre les rôles valides pour éviter une corruption en BD
    const validRoles = new Set(['user', 'assistant', 'system', 'tool']);
    const rows = messages
      .filter(m => m && m.content && validRoles.has(m.role))
      .map(m => [conversationId, m.role, m.content]);

    if (rows.length > 0) {
      await conn.query(
        `INSERT INTO messages (conversation_id, role, content) VALUES ?`,
        [rows]
      );
    }

    await conn.commit();

    console.log(
      `[CONV] ✓ Sauvegardée id=${conversationId} ` +
      `(${rows.length} messages, ${duration || 0}s, patient=${patientId || 'inconnu'})`
    );

    return { conversationId, messageCount: rows.length };

  } catch (err) {
    await conn.rollback();
    console.error('[CONV] Échec sauvegarde :', err.message);
    throw err;
  } finally {
    conn.release();
  }
};

module.exports = {
  getAllConversations,
  getConversationById,
  getConversationsByPatient,
  createConversation,
  updateConversation,
  deleteConversation,
  getMessages,
  addMessage,
  saveFullConversation,
};