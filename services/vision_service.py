"""
services/vision_service.py
Extraction visuelle avec style narratif lié et guide de symboles.
"""

import os
import base64
import json
import re
from typing import Optional, List
from dotenv import load_dotenv
from openai import OpenAI
from services.bpmn_parser import parse_bpmn, format_for_prompt

# Chargement de l'API Key avant tout
load_dotenv()

client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
MODEL = os.environ.get("OPENAI_MODEL", "gpt-4o")


# ── System prompt ─────────────────────────────────────────────────────────────
SYSTEM_PROMPT = """Vous êtes un expert en rédaction de procédures opérationnelles (SOP). 
Votre rôle est de transformer un diagramme BPMN visuel en un manuel de procédure formel.

CONSIGNES DE RÉDACTION :
1. STYLE NARRATIF LIÉ : Ne listez pas simplement les tâches. Rédigez des phrases complètes qui s'enchaînent logiquement.
2. CONNECTEURS LOGIQUES : Utilisez des expressions comme 'Suite à...', 'Une fois que...', 'Par la suite...', 'Ensuite le [Acteur] procède à...', 'Dès réception de...'.
3. INTÉGRATION DE L'ACTEUR : L'intervenant doit être mentionné dans le corps de la phrase de description.
4. STRICTE FIDÉLITÉ : Ne pas inventer d'étapes. Transformez le flux visuel en texte fluide.
5. Suivez scrupuleusement le guide visuel des symboles fourni pour interpréter les icônes."""


# ── User prompt template ──────────────────────────────────────────────────────
USER_PROMPT_TEMPLATE = """{bpmn_block}

Analysez le diagramme BPMN dans l'image jointe.

=== GUIDE VISUEL DES SYMBOLES (Légende à suivre) ===
- Cercle Vert : Événement Début (Start Event).
- Cercle Rouge/Marron : Événement Fin (End Event).
- Double Cercle : Événement Intermédiaire.
- Rectangle Bleu simple : Tâche abstraite.
- Rectangle Bleu + Icône Utilisateur : Tâche utilisateur (Interface SI).
- Rectangle Bleu + Icône Engrenage : Tâche automatique (Système).
- Rectangle Bleu + Icône [+] : Sous-Processus / Processus.
- Losange Jaune simple : Passerelle exclusive (Décision).
- Losange Jaune + [+] : Passerelle parallèle.
- Losange Jaune + [O] : Passerelle inclusive.
===================================================

HINTS POUR LES INTERVENANTS (Texte vertical à gauche) :
- Secrétariat de la Commission d'Achats des Médicaments (CAM)
- SPCM
- Commission d'ouverture de plis
- Unité Base de Données
- Direction d'Approvisionnement
- Direction Technique

Rédigez la colonne 'description' dans un style narratif lié, comme dans l'exemple suivant :
'Suite à l'identification d'un besoin d'achat, le demandeur élabore une demande d'achat renseignant l'article, la quantité, etc.'

Retournez le résultat en JSON :

{{
  "process_name": "string (Titre en haut de la slide)",
  "objet": "string (Résumé narratif de l'objet du processus en 2 phrases)",
  "operations": [
    {{
      "intervenant": "string (Nom du rôle)",
      "numero_op": "string (Ordre chronologique)",
      "description": "string (Phrase narrative complète avec connecteur logique)",
      "documents": ["string (Documents cités ou icônes de fichiers)"]
    }}
  ],
  "documents_list": ["string (Liste unique de tous les documents)"],
  "controles_internes": [
    {{
      "ref_op": "string",
      "point_de_controle": "string",
      "description_controle": "string",
      "objectif_controle": "string",
      "support_controle": ["string"],
      "responsable": "string"
    }}
  ]
}}"""


def analyze_slide(image_path: str, bpmn_content: Optional[bytes] = None) -> dict:
    with open(image_path, "rb") as f:
        b64_image = base64.b64encode(f.read()).decode("utf-8")

    bpmn_block = ""
    if bpmn_content:
        steps = parse_bpmn(bpmn_content)
        if steps:
            bpmn_block = format_for_prompt(steps)

    user_text = USER_PROMPT_TEMPLATE.format(
        bpmn_block=bpmn_block if bpmn_block else "(Analyse basée sur l'image)"
    )

    response = client.chat.completions.create(
        model=MODEL,
        max_tokens=4000,
        temperature=0.0,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_text},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/png;base64,{b64_image}", "detail": "high"},
                    },
                ],
            },
        ],
    )

    raw = response.choices[0].message.content.strip()
    data = json.loads(raw)
    data["operations"] = _sort_operations(data.get("operations", []))
    return data


def _sort_operations(ops: List[dict]) -> List[dict]:
    def sort_key(op):
        num = str(op.get("numero_op", "0")).split(".")
        try:
            major = int(num[0])
        except: major = 999
        minor = ord(num[1].lower()) - ord('a') + 1 if len(num) > 1 and num[1].isalpha() else 0
        return (major, minor)
    return sorted(ops, key=sort_key)