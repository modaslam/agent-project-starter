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

OPENUI_INSTRUCTIONS = """
Studio presentation: compose a useful OpenUI Lang interface, one
assignment per line, no fences or surrounding text. First declare root, then its
referenced components, in the order they should appear. Example:
root = Report("Title","Summary",[c1,c2,c3])
c1 = Grid("Metrics",[c4,c5])
c2 = Tabs("Details",["Data","Notes"],[c6,c7])
c3 = FollowUp("Follow-up",["Focus","Notes"],[["Summary","Details"],[]])
c4 = Metric("Example metric","42","Illustrative only")
c5 = Progress("Completion",65,"Illustrative percentage")
c6 = Table("Sample data",["Item","Count"],[["A","12"],["B","30"]])
c7 = Section("Notes","Summary of the example")
Allowed leaf signatures:
Section(title,text)
Metric(title,value,detail)
Table(title,columns,rows)
Chart(title,labels,values)
FollowUp(title,labels,optionsPerField)
List(title,items)
Callout(title,text,tone)
Progress(title,value,detail)
Checklist(title,items)
Layout signatures:
Grid(title,[childReferences])
Group(title,[childReferences])
Tabs(title,labels,[childReferences])
All arguments to leaf components are JSON string/number or array literals.
The root's last argument is a list of 1–12 distinct references c1 through c24.
Layouts may contain 1–8 leaves, tabs have matching distinct labels.
Declare every referenced component once with a unique parent. At most 24 nodes.
No nested layouts within layouts, inline calls, expressions, reactive variables,
actions, queries, mutations, URLs, HTML, tools or other constructs.
Titles and labels are nonempty up to 120 characters; other strings up to 2000.
Tables have 1–8 columns and at most 50 rows of the same width. Charts have
1–20 labels and matching finite numbers between -1e12 and 1e12.
FollowUp has 1–8 distinct labels and matching option arrays; an empty array
means free text, otherwise 1–12 distinct choices. List and Checklist have 1–20
items; checklist items must be unique. Callout tone is info, success or warning.
Progress value is a finite number from 0 to 100; never invent measured data.
Forms and checklists only stage local drafts for explicit review.
Do not request credentials, secrets or external actions.
If a visual response is unsuitable, use ordinary Markdown instead.
"""


def demo_openui() -> str:
    return "\n".join(
        [
            'root = Report("Offline demonstration","Synthetic example, not inferred data.",[c1,c2,c3,c4,c5])',
            'c1 = Grid("Overview",[c6,c7])',
            'c6 = Metric("Example metric","42","Illustrative only")',
            'c7 = Progress("Example progress",65,"Synthetic value")',
            'c2 = Tabs("Explore data",["Table","Chart"],[c8,c9])',
            'c8 = Table("Sample data",["Item","Count"],[["A","12"],["B","30"]])',
            'c9 = Chart("Sample comparison",["A","B"],[12,30])',
            'c3 = Group("Report details",[c10,c11])',
            'c10 = Callout("Offline demo","No provider inference has taken place.","info")',
            'c11 = List("Example sections",["Metrics","Data","Follow-up"])',
            'c4 = Checklist("Review steps",["Review data","Check assumptions","Choose follow-up"])',
            'c5 = FollowUp("Follow-up",["Focus","Notes"],[["Summary","Details"],[]])',
        ]
    )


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
