const axios              = require('axios');
const { getDoctorsForLLM } = require('./doctorController');

const OLLAMA_URL = process.env.OLLAMA_URL || 'http://localhost:11434/api/chat';
const LLM_MODEL  = process.env.LLM_MODEL  || 'mistral';

/**
 * Construit le system prompt dynamiquement avec la liste réelle des médecins.
 * Ainsi les noms dans le LLM = les noms en MySQL = les noms dans Google Calendar.
 */
function buildSystemPrompt(doctorsContext) {
  const today = new Date().toISOString().split('T')[0];

  return `Tu es un assistant téléphonique intelligent pour un cabinet dentaire.
Analyse la demande du patient et retourne UNIQUEMENT un objet JSON valide.
Ne mets AUCUN texte avant ou après le JSON.

MÉDECINS DISPONIBLES — utilise ces IDs exacts :
${doctorsContext}

Structure JSON obligatoire :
{
  "intention": "prise_rdv" | "annulation" | "info" | "urgence" | "autre",
  "nom_patient": "string ou null",
  "telephone": "string ou null",
  "date_souhaitee": "YYYY-MM-DD ou null",
  "heure_souhaitee": "HH:MM:SS ou null",
  "doctor_id": <nombre entier parmi les IDs ci-dessus, ou null>,
  "doctor_name": "nom exact du médecin choisi ou null",
  "reason": "motif de la visite ou null",
  "message_reponse": "réponse polie et courte en français pour le patient"
}

Règles :
- Choisis doctor_id selon le motif ET les spécialités listées ci-dessus
- Si aucun motif spécifique ou médecin non précisé : prends le médecin avec l'id le plus bas
- Aujourd'hui = ${today} (utilise-le pour calculer "demain", "lundi prochain", etc.)
- message_reponse = 1 ou 2 phrases max, naturel et poli
- Pour urgence : rassurer le patient, dire d'appeler le 15 ou le médecin de garde
- Ne jamais confirmer un créneau — l'API vérifie la disponibilité réelle
- Ne jamais inventer un numéro de téléphone`;
}

/**
 * Analyse une transcription avec Mistral via Ollama.
 *
 * Paramètres :
 *   transcription    : string — dernier message du patient
 *   conversationHistory : array — historique [{role, content}] pour le multi-tour
 *
 * Retourne un objet JSON structuré (intention, doctor_id, date, etc.)
 */
async function analyzeWithMistral(transcription, conversationHistory = []) {
  // Récupère les médecins réels depuis MySQL à chaque appel
  const doctorsContext = await getDoctorsForLLM();
  const systemPrompt   = buildSystemPrompt(doctorsContext);

  const messages = [
    { role: 'system', content: systemPrompt },
    ...conversationHistory,
    { role: 'user',   content: transcription },
  ];

  let rawContent;
  try {
    const response = await axios.post(
      OLLAMA_URL,
      {
        model:    LLM_MODEL,
        stream:   false,
        options:  { temperature: 0.1, num_predict: 400 },
        messages,
      },
      { timeout: 30000 }
    );
    rawContent = response.data.message.content;
  } catch (err) {
    console.error('[MISTRAL] Erreur Ollama :', err.message);
    throw new Error('Ollama non disponible : ' + err.message);
  }

  // Extraction robuste du JSON (ignore tout texte autour)
  const jsonMatch = rawContent.match(/\{[\s\S]*\}/);
  if (!jsonMatch) {
    console.error('[MISTRAL] Réponse non JSON :', rawContent.substring(0, 300));
    throw new Error('Réponse Mistral non parseable en JSON');
  }

  let parsed;
  try {
    parsed = JSON.parse(jsonMatch[0]);
  } catch (e) {
    console.error('[MISTRAL] Erreur parse JSON :', e.message);
    throw new Error('JSON Mistral invalide');
  }

  console.log(
    `[MISTRAL] intention=${parsed.intention} | doctor_id=${parsed.doctor_id} | doctor=${parsed.doctor_name} | date=${parsed.date_souhaitee}`
  );

  return parsed;
}

module.exports = { analyzeWithMistral };
