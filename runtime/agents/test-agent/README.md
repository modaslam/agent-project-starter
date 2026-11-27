# test-agent: generated agent scaffold

Run from the project root:

```sh
python -m runtime doctor --config runtime/agents/test-agent/config.json
python -m runtime --config runtime/agents/test-agent/config.json "Describe the task."
```

Use your virtual-environment Python. Demo output is scripted; it does not interpret the task. For a real model configure provider/model and the provider key in the environment. No credentials are written by initialization. Selected registered toolset: `diagnostics`. Its handlers and validation determine available operations; the declaration does not grant external permissions.

Files: [declaration](definition.json), [instructions](instructions.md), [configuration](config.json), and [project profile](../../../knowledge/projects/test-agent.md). Review the draft profile and link it from the shared knowledge index when ready.

To add tools, define validators/handlers in trusted Python and register a named toolset in runtime/definitions.py; then select its name in definition.json. JSON never imports code. See [agent extension guide](../../../docs/AGENT_DEFINITIONS.md).
