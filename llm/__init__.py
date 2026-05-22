# -*- coding: utf-8 -*-
"""
llm — Module principal de l'assistant vocal pour cabinet dentaire.

Composants :
  cabinet_config       : Configuration métier du cabinet (source de vérité).
  context_loader       : Chargement des scénarios et détection d'intent.
  prompt_builder       : Construction du system prompt pour le LLM.
  tools                : Définition et exécution des outils (function calling).
  api_client           : Client HTTP vers l'API Express (agenda, médecins).
  ollama_client        : Client HTTP vers Ollama (Mistral).
  conversation_manager : Orchestrateur principal des conversations.
"""
