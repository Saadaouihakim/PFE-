# -*- coding: utf-8 -*-
"""
chat_cli.py — Interface de test texte pour valider l'agent sans voix.

Usage :
    python chat_cli.py                          # session basique
    python chat_cli.py --phone 0612345678       # simuler un appel avec téléphone
    python chat_cli.py --debug                  # afficher les logs détaillés
    python chat_cli.py --show-prompt            # afficher ce qui est envoyé au LLM
    python chat_cli.py --show-prompt --phone +33612345678

Commandes en session :
    quit, exit       → quitter
    reset            → redémarrer une nouvelle session
    history          → afficher l'historique complet
    session          → afficher les métadonnées de la session
    prompt           → voir le prompt qui sera envoyé au prochain tour
    toggle           → activer/désactiver l'affichage automatique du prompt
    help             → afficher l'aide
"""
from __future__ import annotations

import argparse
import logging
import sys
import uuid
from typing import Any, Dict, List

from llm.conversation_manager import ConversationManager

# Imports nécessaires pour reconstruire le prompt à des fins d'affichage
from llm.prompt_builder import build_system_prompt
from llm.rag import build_rag_context
from llm.tools import TOOLS_DEFINITION


# ═══════════════════════════════════════════════════════════════════════
# CONFIGURATION GLOBALE
# ═══════════════════════════════════════════════════════════════════════

# Drapeau global modifiable à la volée via la commande "toggle"
_show_prompt_flag: bool = False


def setup_logging(debug: bool) -> None:
    """Configure le logging selon le mode."""
    level = logging.DEBUG if debug else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(name)s] %(levelname)s — %(message)s",
        datefmt="%H:%M:%S",
    )


# ═══════════════════════════════════════════════════════════════════════
# AFFICHAGE
# ═══════════════════════════════════════════════════════════════════════

def print_banner(session_id: str, phone: str = "") -> None:
    """Affiche la bannière de session."""
    print("\n" + "═" * 70)
    print(" �  CABINET DENTAIRE — Assistant vocal (mode texte)")
    print("═" * 70)
    print(f" Session  : {session_id[:8]}")
    if phone:
        print(f" Téléphone: {phone}")
    print(f" Show prompt : {'✓ activé' if _show_prompt_flag else '✗ désactivé'}")
    print(" Commandes : quit, reset, history, session, prompt, toggle, help")
    print("═" * 70 + "\n")


def print_help() -> None:
    """Affiche l'aide."""
    print("\n── Commandes disponibles ──")
    print("  quit, exit   → quitter le programme")
    print("  reset        → nouvelle session (efface l'historique)")
    print("  history      → afficher l'historique complet")
    print("  session      → afficher les métadonnées de session")
    print("  prompt       → afficher le prompt qui sera envoyé au prochain tour")
    print("  toggle       → activer/désactiver l'affichage auto du prompt")
    print("  help         → afficher cette aide")
    print()


def print_prompt_envoye(
    system_prompt: str,
    conversation: List[Dict[str, Any]],
    user_input: str,
) -> None:
    """
    Affiche dans la console exactement ce qui est envoyé au LLM :
      - system prompt complet
      - historique de conversation
      - dernier message patient
      - stats (taille, tokens, tools)
    """
    sep = "═" * 70
    sub = "─" * 70

    print(f"\n{sep}")
    print(" ENVOI VERS LE LLM")
    print(sep)

    # ─── System prompt ──────────────────────────────────────────────
    print(f"\n🔹 SYSTEM PROMPT ({len(system_prompt)} caractères)")
    print(sub)
    print(system_prompt)

    # ─── Historique ─────────────────────────────────────────────────
    # Le LLM verra : [system_prompt] + conversation + nouveau message user
    full_messages = list(conversation) + [{"role": "user", "content": user_input}]

    print(f"\n🔹 HISTORIQUE ({len(full_messages)} messages)")
    print(sub)
    for i, msg in enumerate(full_messages, 1):
        role = msg.get("role", "?")
        content = msg.get("content") or ""
        tool_calls = msg.get("tool_calls") or []

        icon = {
            "user": "�",
            "assistant": "�",
            "tool": "�",
            "system": "️",
        }.get(role, "")

        # Marquer le dernier (= nouveau message qui déclenche l'appel)
        marker = "  ← NOUVEAU" if i == len(full_messages) else ""
        print(f"\n  [{i}] {icon} {role.upper()}{marker}")

        if content:
            for line in content.split("\n"):
                print(f"      {line}")

        if tool_calls:
            for tc in tool_calls:
                fn = tc.get("function", {})
                print(f"      🔧 tool_call: {fn.get('name')}({fn.get('arguments')})")

    # ─── Stats ──────────────────────────────────────────────────────
    total_chars = len(system_prompt) + sum(
        len(m.get("content") or "") for m in full_messages
    )
    print(f"\n🔹 STATS")
    print(sub)
    print(f"   System prompt    : {len(system_prompt)} caractères")
    print(f"   Messages         : {len(full_messages)}")
    print(f"   Total caractères : {total_chars}")
    print(f"   Tokens approx    : ~{total_chars // 4}")
    print(f"   Tools dispo      : {len(TOOLS_DEFINITION)}")
    print(f"{sep}\n")


def reconstruire_prompt(session, user_input: str) -> str:
    """
    Reconstruit le system prompt qui sera utilisé pour ce tour
    (même logique que conversation_manager.process_turn).
    """
    # Récupération du contexte RAG comme le fait le manager
    rag_context = build_rag_context(user_input, top_k=2)

    return build_system_prompt(
        rag_context=rag_context,
        lang=session.lang,
        turn_number=session.turn_count + 1,
        patient_name=session.patient_name,
        caller_phone=session.caller_phone,
    )


# ═══════════════════════════════════════════════════════════════════════
# BOUCLE PRINCIPALE
# ═══════════════════════════════════════════════════════════════════════

def run_session(phone: str = "") -> None:
    """Boucle interactive de conversation."""
    global _show_prompt_flag

    manager = ConversationManager()
    session_id = str(uuid.uuid4())
    session = manager.start_call(call_id=session_id, caller_phone=phone)

    print_banner(session_id, phone)
    print(f"� Assistant : {session.conversation[0]['content']}\n")

    while True:
        try:
            user_input = input("� Patient  : ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n")
            break

        if not user_input:
            continue

        cmd = user_input.lower()

        # ─── Commandes spéciales ────────────────────────────────────
        if cmd in {"quit", "exit", "/quit", "/q"}:
            break

        if cmd == "help" or cmd == "/help":
            print_help()
            continue

        if cmd == "reset" or cmd == "/reset":
            manager.end_call(session)
            session_id = str(uuid.uuid4())
            session = manager.start_call(call_id=session_id, caller_phone=phone)
            print_banner(session_id, phone)
            print(f"� Assistant : {session.conversation[0]['content']}\n")
            continue

        if cmd == "history" or cmd == "/history":
            print("\n── Historique ──")
            for msg in session.conversation:
                role = "�" if msg["role"] == "assistant" else "👤"
                print(f"  {role} [{msg['role']}] {msg['content']}")
            print()
            continue

        if cmd == "session" or cmd == "/session":
            print(f"\n── Session {session.call_id[:8]} ──")
            print(f"  Durée          : {session.duration:.1f}s")
            print(f"  Tours patient  : {session.turn_count}")
            print(f"  Nom            : {session.patient_name or '-'}")
            print(f"  Téléphone      : {session.caller_phone or '-'}")
            print(f"  Langue         : {session.lang}")
            print()
            continue

        if cmd == "prompt" or cmd == "/prompt":
            # Affiche le prompt qui SERAIT envoyé pour un message vide
            print("\n── Aperçu du prompt qui serait envoyé maintenant ──")
            preview_prompt = reconstruire_prompt(session, "[message à venir]")
            print_prompt_envoye(
                preview_prompt,
                session.conversation,
                "[votre prochain message]",
            )
            continue

        if cmd == "toggle" or cmd == "/toggle":
            _show_prompt_flag = not _show_prompt_flag
            status = "✓ ACTIVÉ" if _show_prompt_flag else "✗ DÉSACTIVÉ"
            print(f"\n  Affichage du prompt : {status}\n")
            continue

        # ─── Tour de conversation normal ────────────────────────────

        # Si le mode "show prompt" est actif, afficher AVANT l'appel
        if _show_prompt_flag:
            try:
                prompt_envoye = reconstruire_prompt(session, user_input)
                print_prompt_envoye(prompt_envoye, session.conversation, user_input)
            except Exception as e:
                print(f"⚠️  Impossible d'afficher le prompt : {e}\n")

        print("   ⏳ ...")
        response = manager.process_turn(session, user_input)
        print(f"� Assistant : {response}\n")

    manager.end_call(session)
    print("\nSession terminée. À bientôt !\n")


# ═══════════════════════════════════════════════════════════════════════
# ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════

def main() -> int:
    global _show_prompt_flag

    parser = argparse.ArgumentParser(
        description="Interface de test texte pour l'agent vocal dentaire.",
    )
    parser.add_argument(
        "--phone",
        default="",
        help="Téléphone simulé de l'appelant (ex: +33612345678)",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Logs détaillés (DEBUG)",
    )
    parser.add_argument(
        "--show-prompt",
        action="store_true",
        help="Afficher le prompt envoyé au LLM à chaque tour",
    )
    args = parser.parse_args()

    setup_logging(args.debug)
    _show_prompt_flag = args.show_prompt

    run_session(phone=args.phone)
    return 0


if __name__ == "__main__":
    sys.exit(main())