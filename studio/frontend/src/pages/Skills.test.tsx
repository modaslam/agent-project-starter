import { fireEvent, screen, waitFor } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import {
  getSkill,
  getSkills,
  previewSkillImport,
  saveAgentInstructions,
  saveSkill,
} from '../api/client';
import { editor, renderStudio, setupStudioTests } from '../testing/studioTestHarness';

vi.mock('../api/client');
setupStudioTests();

it('reviews an imported skill before saving it and applies an editable copy to an agent', async () => {
  const url = 'https://example.com/raw/SKILL.md';
  const entry = {
    name: 'local-procedure',
    source: 'studio' as const,
    text: '# Approved procedure',
    revision: 'a'.repeat(64),
  };
  vi.mocked(getSkills).mockResolvedValueOnce([]).mockResolvedValue([entry]);
  vi.mocked(getSkill).mockResolvedValue(entry);
  vi.mocked(previewSkillImport).mockResolvedValue({ text: '# Imported procedure' });
  vi.mocked(saveSkill).mockResolvedValue(entry);
  renderStudio('/skills');
  fireEvent.click(await screen.findByText('Import Markdown'));
  fireEvent.change(screen.getByLabelText('Raw Markdown URL'), { target: { value: url } });
  fireEvent.click(screen.getByRole('button', { name: 'Preview from URL' }));
  await screen.findByDisplayValue('# Imported procedure');
  expect(previewSkillImport).toHaveBeenCalledExactlyOnceWith(url, expect.anything());
  expect(saveSkill).not.toHaveBeenCalled();
  fireEvent.change(screen.getByLabelText('Skill name'), { target: { value: entry.name } });
  fireEvent.change(screen.getByLabelText('Skill instructions'), { target: { value: entry.text } });
  fireEvent.click(screen.getByRole('button', { name: 'Save skill' }));
  expect(await screen.findByText(`Saved ${entry.name} to the local library.`)).toBeTruthy();
  await screen.findByRole('option', { name: editor.name });
  fireEvent.change(screen.getByLabelText('Agent'), { target: { value: editor.name } });
  fireEvent.click(screen.getByRole('button', { name: 'Prepare instructions' }));
  const draft = await screen.findByLabelText<HTMLTextAreaElement>('Review agent instructions');
  expect(draft.value).toContain(entry.text);
  expect(saveAgentInstructions).not.toHaveBeenCalled();
  const revised = `${draft.value}\nUse for reviewed requests.`;
  fireEvent.change(draft, { target: { value: revised } });
  fireEvent.click(screen.getByRole('button', { name: 'Save agent instructions' }));
  await waitFor(() =>
    expect(saveAgentInstructions).toHaveBeenCalledExactlyOnceWith(
      editor.name,
      editor.instructions_revision,
      revised,
    ),
  );
});
