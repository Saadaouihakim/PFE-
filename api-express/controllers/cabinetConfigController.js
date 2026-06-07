const Config = require('../models/CabinetConfig');

// GET /api/config
const getAll = async (req, res) => {
  try {
    res.json(await Config.getAll());
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
};

// GET /api/config/:cle
const getOne = async (req, res) => {
  try {
    const { COLUMNS } = require('../models/CabinetConfig');
    if (!COLUMNS.has(req.params.cle)) {
      return res.status(404).json({ error: `Colonne "${req.params.cle}" inconnue` });
    }
    const valeur = await Config.get(req.params.cle);
    res.json({ cle: req.params.cle, valeur });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
};

// PUT /api/config/:cle   — body : { valeur: ... }
const updateOne = async (req, res) => {
  try {
    const { valeur } = req.body;
    if (valeur === undefined) {
      return res.status(400).json({ error: 'Champ "valeur" requis dans le body' });
    }
    const saved = await Config.set(req.params.cle, valeur);
    res.json({ cle: req.params.cle, valeur: saved });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
};

// POST /api/config/bulk  — body : { nom_cabinet: '...', scanner_present: true, ... }
const bulk = async (req, res) => {
  try {
    if (!req.body || !Object.keys(req.body).length) {
      return res.status(400).json({ error: 'Body vide' });
    }
    const results = await Config.bulkSet(req.body);
    res.json({ success: true, updated: results });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
};

module.exports = { getAll, getOne, updateOne, bulk };
