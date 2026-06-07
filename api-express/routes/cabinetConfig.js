const express    = require('express');
const router     = express.Router();
const { getAll, getOne, updateOne, bulk } = require('../controllers/cabinetConfigController');
const { requireAuth, requireRole }        = require('../middleware/auth');

// Lecture publique (le répondeur IA en a besoin sans token)
router.get('/',         getAll);
router.get('/:cle',     getOne);

// Écriture réservée aux admins et réceptionnistes
router.put('/:cle',     requireAuth, requireRole('admin', 'receptionist'), updateOne);
router.post('/bulk',    requireAuth, requireRole('admin', 'receptionist'), bulk);

module.exports = router;
