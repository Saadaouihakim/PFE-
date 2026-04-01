const axios = require('axios');

const SYSTEM_PROMPT = `Tu es un assistant téléphonique intelligent pour un groupe de cabinet dentaire en Tunisie.
Analyse la demande du patient et retourne UNIQUEMENT un objet JSON valide, sans aucun texte avant ou après.

Structure JSON obligatoire :
{
  "intention": "prise_rdv" | "annulation" | "info" | "urgence" | "autre",
  "nom_patient": "string ou null",
  "telephone": "string ou null",
  "date_souhaitee": "YYYY-MM-DD ou null",
  "heure_souhaitee": "HH:MM:SS ou null",
  "doctor_id": nombre ou null,
  "reason": "motif de la visite ou null",
  "message_reponse": "message poli en français à dire au patient"
}

Règles importantes :
- Si le patient ne précise pas de médecin, doctor_id = 1 par défaut
- Si la date est "demain", calcule par rapport à aujourd'hui
- Si la date est "lundi prochain", trouve la date exacte
- message_reponse doit être court, poli et naturel en français
- Pour urgence : rassurer le patient dans message_reponse
- Ne jamais inventer un numéro de téléphone`;

async function analyzeWithMistral(transcription) {
  const response = await axios.post(
    'http://localhost:11434/api/chat',
    {
      model:   'mistral',
      stream:  false,
      options: { temperature: 0.1 },
      messages: [
        { role: 'system', content: SYSTEM_PROMPT },
        { role: 'user',   content: transcription },
      ],
    },
    { timeout: 30000 }
  );
  return response.data.message.content;
}

module.exports = { analyzeWithMistral };
