"""
services/llm_service.py
Extraction XML avec mise en forme narrative pour manuel de procédure (SOP).
"""
import os
import json
import re
from dotenv import load_dotenv
from openai import OpenAI
from services.vision_service import _sort_operations

# Chargement de l'API Key
load_dotenv()

client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
MODEL = os.environ.get("OPENAI_MODEL", "gpt-4o")

def minify_xml(xml_content: str) -> str:
    """Réduit le poids du XML en supprimant les données graphiques pour économiser des tokens."""
    clean_xml = re.sub(r'<[^>]*:BPMNDiagram.*?</[^>]*:BPMNDiagram>', '', xml_content, flags=re.DOTALL | re.IGNORECASE)
    clean_xml = re.sub(r'<!--.*?-->', '', clean_xml, flags=re.DOTALL)
    clean_xml = re.sub(r'\n\s*\n', '\n', clean_xml)
    return clean_xml.strip()

SYSTEM_PROMPT = """Vous êtes un expert en rédaction de procédures opérationnelles (SOP). 
Votre rôle est de transformer le code XML BPMN en un manuel de procédure formel en français.

RÈGLES DE RÉDACTION NARRATIVE :
1. STYLE LIÉ : Ne listez pas simplement les tâches. Rédigez des phrases complètes qui s'enchaînent logiquement.
2. CONNECTEURS LOGIQUES : Utilisez des expressions comme 'Suite à...', 'Une fois que...', 'Par la suite...', 'Ensuite le [Acteur] procède à...', 'Dès réception de...'.
3. INTÉGRATION DE L'ACTEUR : L'intervenant doit être mentionné dans le corps de la phrase de description.
4. Le résultat doit ressembler en tout point à une procédure officielle (Style SOP / Grant Thornton)."""

USER_PROMPT = """Analysez le XML BPMN suivant pour le processus '{process_title}'.
Transformez la logique du flux en une suite d'opérations rédigées de manière narrative et liée.

SCHEMA JSON ATTENDU :
{{
  "process_name": "{process_title}",
  "objet": "string (Résumé narratif de l'objet du processus en 2 phrases)",
  "operations": [
    {{
      "intervenant": "string (Nom du rôle)",
      "numero_op": "string (1, 2, 3...)",
      "description": "string (Phrase narrative complète avec connecteur logique, ex: 'Suite à...', 'Ensuite le [Rôle]...')",
      "documents": ["string (Documents liés trouvés dans le XML)"]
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
}}

CONTENU XML :
{xml_content}
"""

def analyze_bpmn_xml(xml_content: str, process_id: str, process_title: str) -> dict:
    """Analyse le XML minifié via GPT-4o."""
    shrunk_xml = minify_xml(xml_content)
    prompt = USER_PROMPT.format(process_title=process_title, process_id=process_id, xml_content=shrunk_xml)
    
    response = client.chat.completions.create(
        model=MODEL,
        temperature=0.0,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt}
        ]
    )
    
    data = json.loads(response.choices[0].message.content)
    # On réutilise la fonction de tri du vision_service pour la cohérence
    data["operations"] = _sort_operations(data.get("operations", []))
    return data