import { readFileSync, writeFileSync } from 'node:fs';
import { openuiChatLibrary } from '@openuidev/react-ui/genui-lib';

const prompt = openuiChatLibrary.prompt({
  toolCalls: false,
  bindings: true,
  additionalRules: [
    'Studio is local-only. ToAssistant actions prepare an editable draft for explicit user review; they do not send messages. Label buttons accordingly.',
    'Do not use OpenUrl, external images, sources, Query, Mutation, Run or Cloud protocol sections. Never request credentials or secrets.',
    'Use TextContent for ordinary prose. Never invent measured data or citations.',
  ],
  examples: [
    'root = Card([CardHeader("Summary"), TextContent("An ordinary answer with **Markdown** formatting.")])',
    'root = Card([CardHeader("Report"), table, Buttons([Button("Prepare follow-up", @ToAssistant("Explain the results"))])])\ntable = Table([Col("Item", ["A", "B"]), Col("Count", [12, 30], "number")])',
  ],
});
const target = new URL('../../backend/openui_prompt.txt', import.meta.url);
const generated = `${prompt.trim()}\n`;
if (process.argv.includes('--check')) {
  if (readFileSync(target, 'utf8') !== generated)
    throw new Error('OpenUI prompt drift; run npm run openui:generate');
} else {
  writeFileSync(target, generated);
}
