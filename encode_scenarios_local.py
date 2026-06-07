"""
encode_scenarios_local.py
─────────────────────────
Encode les scénarios depuis un CSV local et les stocke dans ChromaDB local.
100% offline — aucune dépendance externe sauf sentence-transformers et chromadb.

Usage :
    source /home/saadaoui/voskenv/bin/activate
    python3 encode_scenarios_local.py --csv /home/saadaoui/PFE/data/scenarios.csv
"""

import os
import csv
import argparse
import chromadb
from sentence_transformers import SentenceTransformer

# ── Config ────────────────────────────────────────────────────────────────────
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["HF_DATASETS_OFFLINE"]  = "1"

MODEL_PATH  = "/home/saadaoui/PFE/models/multilingual-e5-small"
CHROMA_PATH = "/home/saadaoui/PFE/chroma_db"
COLLECTION  = "scenarios"
BATCH_SIZE  = 50

# ── Helpers ───────────────────────────────────────────────────────────────────
def safe(val) -> str:
    s = str(val).strip() if val is not None else ""
    return "" if s.lower() in ("nan", "none", "") else s


def get_parent_direct(scenario_id: str, lookup: dict):
    row = lookup.get(scenario_id)
    if row is None:
        return None
    parent_raw = safe(row.get("parent_id", ""))
    if not parent_raw:
        return None
    parent_id = parent_raw.split(",")[0].strip()
    return lookup.get(parent_id)


def build_chunk_text(row: dict, lookup: dict) -> str:
    parts = []

    kw = safe(row.get("keywords", ""))
    if kw:
        parts.append(kw.replace(",", " "))

    v = safe(row.get("variantes", ""))
    if v:
        parts.append(v)

    p = safe(row.get("patient_dit", ""))
    if p:
        parts.append(p)

    c = safe(row.get("context", ""))
    if c:
        parts.append(c)

    i = safe(row.get("intent", ""))
    if i:
        parts.append(i)

    r = safe(row.get("remarques", ""))
    if r:
        parts.append(r)

    cm = safe(row.get("condition_metier", ""))
    if cm:
        parts.append(cm)

    parent = get_parent_direct(safe(row.get("scenario_id", "")), lookup)
    if parent is not None:
        pp = safe(parent.get("patient_dit", ""))
        if pp:
            parts.append(pp)

    return " | ".join(parts)


def build_metadata(row: dict) -> dict:
    return {
        "scenario_id":      safe(row.get("scenario_id", "")),
        "cas_usage":        safe(row.get("cas_usage", "")),
        "intent":           safe(row.get("intent", "")),
        "patient_dit":      safe(row.get("patient_dit", "")),
        "ia_repond":        safe(row.get("ia_repond", "")),
        "action_attendue":  safe(row.get("action_attendue", "")),
        "remarques":        safe(row.get("remarques", "")),
        "condition_metier": safe(row.get("condition_metier", "")),
        "type_patient":     safe(row.get("type_patient", "")),
        "scenario_type":    safe(row.get("scenario_type", "")),
        "parent_id":        safe(row.get("parent_id", "")),
        "step":             str(row.get("step", "")),
    }


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", required=True, help="Chemin vers le fichier CSV des scénarios")
    args = parser.parse_args()

    # 1. Lire le CSV sans pandas
    print(f"\n📂 Lecture du CSV : {args.csv}")
    with open(args.csv, newline='', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    cas_usage_set = set(r.get("cas_usage", "") for r in rows)
    print(f"✅ {len(rows)} scénarios | {len(cas_usage_set)} cas d'usage")

    lookup = {r["scenario_id"]: r for r in rows}

    # 2. Charger le modèle local
    print(f"\n🔄 Chargement du modèle : {MODEL_PATH}")
    model = SentenceTransformer(MODEL_PATH)
    print(f"✅ Modèle chargé — dim={model.get_sentence_embedding_dimension()}")

    # 3. Préparer les textes
    texts     = [build_chunk_text(r, lookup) for r in rows]
    ids       = [str(r["scenario_id"]) for r in rows]
    metadatas = [build_metadata(r) for r in rows]

    # Préfixe "passage:" obligatoire pour e5 à l'indexation
    texts_with_prefix = ["passage: " + t for t in texts]

    # 4. Générer les embeddings
    print(f"\n🧠 Génération des embeddings ({len(texts_with_prefix)} chunks)...")
    embeddings = model.encode(
        texts_with_prefix,
        batch_size=32,
        normalize_embeddings=True,
        show_progress_bar=True
    ).tolist()
    print("✅ Embeddings générés")

    # 5. Connexion ChromaDB local
    print(f"\n💾 ChromaDB local : {CHROMA_PATH}")
    os.makedirs(CHROMA_PATH, exist_ok=True)
    chroma_client = chromadb.PersistentClient(path=CHROMA_PATH)

    try:
        chroma_client.delete_collection(COLLECTION)
        print("🗑️  Ancienne collection supprimée")
    except Exception:
        print("ℹ️  Pas d'ancienne collection à supprimer")

    col = chroma_client.get_or_create_collection(
        name=COLLECTION,
        metadata={"hnsw:space": "cosine"}
    )
    print("✅ Collection créée")

    # 6. Écriture par lots
    total = len(texts)
    print(f"\n📝 Écriture dans ChromaDB (lots de {BATCH_SIZE})...")
    for i in range(0, total, BATCH_SIZE):
        end = min(i + BATCH_SIZE, total)
        col.add(
            documents=texts[i:end],
            embeddings=embeddings[i:end],
            ids=ids[i:end],
            metadatas=metadatas[i:end]
        )
        print(f"  {end}/{total} scénarios ✓")

    print(f"\n✅ {col.count()} scénarios écrits dans ChromaDB")

    # 7. Test de retrieval
    print("\n" + "=" * 60)
    print("TEST DE RETRIEVAL")
    print("=" * 60)

    test_queries = [
        ("bonjour je veux un rendez-vous", "Ouverture_appel_A"),
        ("je veux annuler mon rendez-vous", "ADMIN_annulation"),
        ("j'ai très mal à la dent",        "URG_interne_douleur_vive"),
        ("blanchiment des dents",           "ESTH_1"),
        ("est-ce remboursé",                "PARO_4"),
    ]

    for query, expected in test_queries:
        vec = model.encode(
            ["query: " + query],
            normalize_embeddings=True
        ).tolist()

        res = col.query(
            query_embeddings=vec,
            n_results=3,
            include=["distances", "metadatas"]
        )

        top_id    = res["metadatas"][0][0]["scenario_id"] if res["metadatas"][0] else "?"
        top_score = round(1 - res["distances"][0][0], 3)  if res["distances"][0] else 0
        status    = "✅" if top_score >= 0.75 else ("⚠️" if top_score >= 0.45 else "❌")

        print(f"\n  Query   : {query}")
        print(f"  Attendu : {expected}")
        print(f"  Trouvé  : {top_id} — score {top_score}  {status}")

    print(f"\n{'='*60}")
    print(f"✅ Terminé — ChromaDB persisté dans : {CHROMA_PATH}")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
