import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { createParser, generateSystemPrompt } from '@openuidev/lang-core';
import { openuiChatLibrary, openuiChatPromptOptions } from '@openuidev/react-ui/genui-lib';

// Curate the pinned upstream rules: omit fabricated data and features Studio does
// not dispatch (external images, sources, navigation). Keep composition guidance.
const upstream = openuiChatPromptOptions;
const excludedRules =
  /^(When asked about data|Every image slot|If no image URL|Argument-order trap: Image|Card items have NO per-item action|Only add Buttons|Pass sources on Card)/;
const officialRules = upstream.additionalRules.filter((rule) => !excludedRules.test(rule));
const examples = upstream.examples.filter((example) => /^Example (2|5) —/.test(example));
if (officialRules.length !== upstream.additionalRules.length - 7 || examples.length !== 2)
  throw new Error('Review OpenUI upstream prompt options before updating the pinned library');
const library = openuiChatLibrary.toSpec();
for (const example of examples) {
  const program = example.slice(example.indexOf('root ='));
  const { root, meta, queryStatements, mutationStatements } = createParser(
    openuiChatLibrary.toJSONSchema(),
    openuiChatLibrary.root,
  ).parse(program);
  if (
    !root ||
    meta.incomplete ||
    meta.errors.length ||
    meta.unresolved.length ||
    queryStatements.length ||
    mutationStatements.length ||
    /https?:|@OpenUrl/.test(program)
  )
    throw new Error('A selected official OpenUI example no longer fits Studio');
}
const promptOptions = {
  toolCalls: false,
  bindings: true,
  additionalRules: [
    ...officialRules,
    'Studio is local-only. ToAssistant actions prepare an editable draft for explicit user review; they do not send messages. Label buttons accordingly.',
    'Do not use OpenUrl, external images, sources, Query, Mutation, Run or Cloud protocol sections. Never request credentials or secrets.',
    'Use TextContent for ordinary prose. Never invent measured data or citations. The examples below use illustrative data only; do not treat those figures as facts.',
  ],
  examples: [
    ...examples,
    'root = Card([CardHeader("Summary"), TextContent("An ordinary answer with **Markdown** formatting.")])',
    'root = Card([Form("review", Buttons([Button("Prepare follow-up", @ToAssistant("Review the notes"))]), [FormControl("Notes", Input("notes", "Add notes"))])])',
  ],
};
const prompt = `${generateSystemPrompt({ library, promptOptions }).trim()}\n`;
if (Buffer.byteLength(prompt) > 45000)
  throw new Error('OpenUI prompt leaves too little room for conversation context');
const artifacts = {
  'library_spec.json': `${JSON.stringify(library)}\n`,
  'prompt.txt': prompt,
};
const outputDir = new URL('../../backend/resources/openui/', import.meta.url);
const check = process.argv.includes('--check');
if (!check) mkdirSync(outputDir, { recursive: true });
for (const [name, content] of Object.entries(artifacts)) {
  const target = new URL(name, outputDir);
  if (check) {
    if (readFileSync(target, 'utf8') !== content)
      throw new Error(`${name} drift; run npm run openui:generate`);
  } else {
    writeFileSync(target, content);
  }
}
