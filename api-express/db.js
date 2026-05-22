const path = require('path');
require('dotenv').config({ path: path.join(__dirname, '.env') });

const mysql = require('mysql2/promise');

const pool = mysql.createPool({
  host:               process.env.DB_HOST,
  port:               process.env.DB_PORT,
  user:               process.env.DB_USER,
  password:           process.env.DB_PASSWORD,
  database:           process.env.DB_NAME,
  waitForConnections: true,
  connectionLimit:    10,
});

pool.getConnection()
  .then(conn => {
    console.log('[DB] Connexion MySQL OK');
    conn.release();
  })
  .catch(err => {
    console.error('[DB] Erreur connexion MySQL :', err.message);
    process.exit(1);
  });

module.exports = pool;