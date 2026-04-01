# -*- coding: utf-8 -*-
"""
test_text.py
Test de la chaîne complète SANS Vosk et SANS AudioSocket.
Simule exactement ce que ferait stt_bridge.py après transcription audio.

Lancement :
    source ~/voskenv/bin/activate
    cd /home/saadaoui/PFE
    python3 test_text.py
"""

import sys
import logging

sys.path.insert(0, "/home/saadaoui/PFE")

# ── Logging console ───────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s — %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("TestText")

# ── Warm-up cache ─────────────────────────────────────────────────────────────
logger.info("═══════════════════════════════════════")
logger.info("  Démarrage Test Texte")
logger.info("═══════════════════════════════════════")

from llm.llm_cache import warm_up
warm_up()

# ── Initialisation ConversationManager ───────────────────────────────────────
from llm.conversation_manager import ConversationManager

conv_manager = ConversationManager()
session      = conv_manager.start_call(call_id="test_text_001")

# Affiche le message d'accueil (ce qu'Asterisk enverrait au TTS)
accueil = session.conversation[0]['content']
print("\n" + "═" * 60)
print(f"🤖 Assistant : {accueil}")
print("═" * 60)
print("💡 Tape ton message et appuie sur Entrée.")
print("   Commandes spéciales :")
print("   'quit' ou 'exit' → terminer la session")
print("   'reset'          → démarrer un nouvel appel")
print("═" * 60 + "\n")

# ── Boucle interactive ────────────────────────────────────────────────────────
try:
    while True:
        try:
            user_input = input("👤 Patient   : ").strip()
        except EOFError:
            # Ctrl+D
            break

        if not user_input:
            continue

        # Commande quit
        if user_input.lower() in ("quit", "exit", "q"):
            print("\n📴 Fin de session demandée.")
            break

        # Commande reset → nouvel appel
        if user_input.lower() == "reset":
            conv_manager.end_call(session)
            session = conv_manager.start_call(call_id="test_text_002")
            accueil = session.conversation[0]['content']
            print(f"\n🔄 Nouvelle session démarrée.")
            print(f"🤖 Assistant : {accueil}\n")
            continue

        # ── Envoi au LLM (même chemin que stt_bridge.py) ─────────────────
        print("   ⏳ Traitement en cours...")
        response = conv_manager.process_turn(session, user_input)
        print(f"🤖 Assistant : {response}\n")

except KeyboardInterrupt:
    print("\n\n⚠️  Interruption clavier (Ctrl+C)")

# ── Clôture propre ────────────────────────────────────────────────────────────
finally:
    conv_manager.end_call(session)
    print("\n✅ Session terminée proprement.")
    print(f"   Durée        : {session.duration:.1f}s")
    print(f"   Tours        : {session.turn_count}")
    print(f"   Dernier intent : {session.last_intent}")
