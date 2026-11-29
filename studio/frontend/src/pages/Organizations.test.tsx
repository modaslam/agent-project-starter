import { fireEvent, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import {
  getCollaborations,
  getOrganizations,
  saveOrganizationTeam,
  createCollaboration,
  contributeCollaboration,
} from '../api/client';
import { setupStudioTests, renderStudio } from '../testing/studioTestHarness';

vi.mock('../api/client');
setupStudioTests();

describe('Organizations', () => {
  it('saves a team and copies its current roles and handoffs into a collaboration draft', async () => {
    const author = {
      id: 'a'.repeat(32),
      agent: 'diagnostics',
      role: 'Writer',
      responsibility: 'Draft the memo',
    };
    const reviewer = {
      id: 'b'.repeat(32),
      agent: 'test-agent',
      role: 'Reviewer',
      responsibility: 'Check the memo',
    };
    const catalog = {
      revision: 'c'.repeat(32),
      roles: [author, reviewer],
      teams: [],
      role_capacity: 64,
      team_capacity: 32,
    };
    const team = {
      title: 'Memo team',
      objective: 'Improve a memo',
      role_ids: [author.id, reviewer.id],
      handoffs: [{ source: 0, target: 1 }],
    };
    vi.mocked(getOrganizations).mockResolvedValue(catalog);
    vi.mocked(saveOrganizationTeam).mockResolvedValue({
      ...catalog,
      revision: 'd'.repeat(32),
      teams: [{ id: 'e'.repeat(32), ...team }],
    });
    vi.mocked(getCollaborations).mockResolvedValue({ sessions: [], capacity: 32 });
    renderStudio('/organizations');
    fireEvent.click(await screen.findByRole('button', { name: 'New team' }));
    fireEvent.change(screen.getByLabelText('Team title'), { target: { value: team.title } });
    fireEvent.change(screen.getByLabelText('Shared objective'), {
      target: { value: team.objective },
    });
    fireEvent.change(screen.getByLabelText('Team role 1'), { target: { value: author.id } });
    fireEvent.change(screen.getByLabelText('Team role 2'), { target: { value: reviewer.id } });
    fireEvent.click(screen.getByRole('button', { name: 'Sequential' }));
    fireEvent.click(screen.getByRole('button', { name: 'Save team' }));
    const link = await screen.findByRole('link', { name: 'Use team' });
    expect(saveOrganizationTeam).toHaveBeenCalledWith({ revision: catalog.revision, team });
    fireEvent.click(link);
    expect((await screen.findByLabelText<HTMLInputElement>('Title')).value).toBe(team.title);
    expect(screen.getByLabelText<HTMLInputElement>('Role 1 name').value).toBe(author.role);
    expect(screen.getByLabelText<HTMLTextAreaElement>('Role 2 responsibility').value).toBe(
      reviewer.responsibility,
    );
    expect(
      screen.getByRole('button', { name: 'Remove handoff from Writer to Reviewer' }),
    ).toBeTruthy();
    expect(createCollaboration).not.toHaveBeenCalled();
    expect(contributeCollaboration).not.toHaveBeenCalled();
  });
});
