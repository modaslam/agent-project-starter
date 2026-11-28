"""Provider-independent presentation instructions and offline demonstration."""

import json

STRUCTURED_INSTRUCTIONS = """
Studio response presentation: respond with a single JSON object, without code fences,
matching this version 1 contract. Use only the component types below. All fields shown
are required; no extra fields, URLs, HTML, JavaScript, actions, or nested components.
Use ordinary text for all labels and content. If unsuitable, respond in Markdown instead.
{"version":1,"title":"Report title","summary":"Plain-text summary","components":[...]}
Components (1–12):
{"type":"text","title":"Section","text":"Report section"}
{"type":"card","title":"Metric","value":"42","detail":"Explanation"}
{"type":"table","title":"Table","columns":["Name","Value"],"rows":[["Example","42"]]}
{"type":"chart","title":"Chart","items":[{"label":"Example","value":42}]}
{"type":"form","title":"Follow-up","fields":[{"label":"Your preference","kind":"text","options":[]}]}
Form kinds: text or select; select requires 1–12 distinct string options.
Use distinct field labels, at most 8 fields. Charts have 1–20 finite signed values
between -1e12 and 1e12. Tables have 1–8 columns and at most 50 equally wide rows.
Titles and labels are nonempty and at most 120 characters; other strings at most
2000 characters. Forms only prepare a local follow-up draft for user review.
Do not request credentials, secrets, or external actions.
"""


def demo_response() -> str:
    return json.dumps(
        {
            "version": 1,
            "title": "Offline demonstration",
            "summary": "Synthetic example, not inferred or measured data.",
            "components": [
                {
                    "type": "card",
                    "title": "Example metric",
                    "value": "42",
                    "detail": "Illustrative only",
                },
                {
                    "type": "table",
                    "title": "Sample data",
                    "columns": ["Item", "Count"],
                    "rows": [["A", "12"], ["B", "30"]],
                },
                {
                    "type": "chart",
                    "title": "Sample comparison",
                    "items": [{"label": "A", "value": 12}, {"label": "B", "value": 30}],
                },
                {
                    "type": "text",
                    "title": "Report",
                    "text": "This example demonstrates local rendering.",
                },
                {
                    "type": "form",
                    "title": "Follow-up",
                    "fields": [
                        {"label": "Focus", "kind": "select", "options": ["Summary", "Details"]},
                        {"label": "Notes", "kind": "text", "options": []},
                    ],
                },
            ],
        }
    )
