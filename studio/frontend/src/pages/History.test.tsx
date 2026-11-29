import { fireEvent, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import {
  getPlaygroundRun,
  getRunHistory,
  getRunRecord,
  deleteRunRecord,
  archiveRuns,
  updateHistorySettings,
  importArchive,
  startPlaygroundRun,
} from '../api/client';
import { setupStudioTests, renderStudio } from '../testing/studioTestHarness';

vi.mock('../api/client');
setupStudioTests();

describe('History', () => {
  it('shows saved history, retrieves a historical flowchart, and never starts a run', async () => {
    const id = 'a'.repeat(32);
    const run = {
      run_id: id,
      response_format: 'markdown' as const,
      agent: 'diagnostics',
      provider: 'demo' as const,
      model: null,
      status: 'COMPLETED' as const,
      elapsed_ms: 100,
      history_saved: true,
      events: [{ stage: 'finished' as const, elapsed_ms: 100 }],
    };
    vi.mocked(getRunHistory).mockResolvedValue({
      capacity: 200,
      retention_days: 90,
      auto_archive: false,
      archive_capacity: 2000,
      archived_runs: [],
      runs: [{ ...run, saved_at: '2026-11-28T12:00:00Z', input_tokens: null, output_tokens: null }],
    });
    vi.mocked(getRunRecord).mockResolvedValue({
      saved_at: '2026-11-28T12:00:00Z',
      prompt: 'Previous prompt',
      run,
    });
    renderStudio('/history');
    fireEvent.click(await screen.findByRole('button', { name: /diagnostics/ }));
    expect(await screen.findByText('Previous prompt')).toBeTruthy();
    fireEvent.click(screen.getByRole('link', { name: 'View flowchart' }));
    expect(await screen.findByRole('heading', { name: 'Historical Playground run' })).toBeTruthy();
    expect(await screen.findByRole('button', { name: /Run finished/ })).toBeTruthy();
    expect(startPlaygroundRun).not.toHaveBeenCalled();
    expect(getPlaygroundRun).not.toHaveBeenCalled();
  });

  it('requires explicit confirmation before deleting local run history', async () => {
    const id = 'a'.repeat(32);
    const run = {
      run_id: id,
      response_format: 'markdown' as const,
      agent: 'diagnostics',
      provider: 'demo' as const,
      model: null,
      status: 'COMPLETED' as const,
      elapsed_ms: 100,
      history_saved: true,
      events: [],
    };
    vi.mocked(getRunHistory).mockResolvedValue({
      capacity: 200,
      retention_days: 90,
      auto_archive: false,
      archive_capacity: 2000,
      archived_runs: [],
      runs: [{ ...run, saved_at: '2026-11-28T12:00:00Z', input_tokens: null, output_tokens: null }],
    });
    vi.mocked(getRunRecord).mockResolvedValue({
      saved_at: '2026-11-28T12:00:00Z',
      prompt: 'Previous prompt',
      run,
    });
    vi.mocked(deleteRunRecord).mockResolvedValue({
      capacity: 200,
      retention_days: 90,
      runs: [],
      auto_archive: false,
      archive_capacity: 2000,
      archived_runs: [],
    });
    renderStudio('/history');
    fireEvent.click(await screen.findByRole('button', { name: /diagnostics/ }));
    fireEvent.click(await screen.findByRole('button', { name: 'Delete run' }));
    expect(deleteRunRecord).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Confirm deletion' }));
    expect(await screen.findByText('Stored run deleted.')).toBeTruthy();
    expect(deleteRunRecord).toHaveBeenCalledWith(id);
  });

  it('archives selected runs and inspects archived responses without executing', async () => {
    const id = 'b'.repeat(32);
    const run = {
      run_id: id,
      response_format: 'markdown' as const,
      agent: 'diagnostics',
      provider: 'demo' as const,
      model: null,
      status: 'COMPLETED' as const,
      elapsed_ms: 100,
      history_saved: true,
      events: [{ stage: 'finished' as const, elapsed_ms: 100 }],
    };
    const summary = {
      ...run,
      saved_at: '2026-11-28T12:00:00Z',
      input_tokens: null,
      output_tokens: null,
    };
    const initial = {
      capacity: 200,
      retention_days: 90,
      auto_archive: false,
      archive_capacity: 2000,
      runs: [summary],
      archived_runs: [],
    };
    vi.mocked(getRunHistory).mockResolvedValue(initial);
    vi.mocked(archiveRuns).mockResolvedValue({ ...initial, runs: [], archived_runs: [summary] });
    vi.mocked(getRunRecord).mockResolvedValue({
      saved_at: summary.saved_at,
      prompt: 'Archived prompt',
      run,
    });
    renderStudio('/history');
    fireEvent.click(await screen.findByRole('checkbox', { name: 'Select matching runs' }));
    fireEvent.click(screen.getByRole('button', { name: 'Archive selected (1)' }));
    expect(await screen.findByText('Selected runs archived.')).toBeTruthy();
    expect(archiveRuns).toHaveBeenCalledWith([id]);
    fireEvent.click(screen.getByRole('button', { name: 'Archives (1)' }));
    fireEvent.click(await screen.findByRole('button', { name: /diagnostics/ }));
    expect(await screen.findByText('Archived prompt')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Archive run' })).toBeNull();
    fireEvent.click(screen.getByRole('link', { name: 'View flowchart' }));
    expect(await screen.findByRole('heading', { name: 'Historical Playground run' })).toBeTruthy();
    expect(startPlaygroundRun).not.toHaveBeenCalled();
  });

  it('saves explicit history retention and automatic archive settings', async () => {
    const initial = {
      capacity: 200,
      retention_days: 90,
      auto_archive: false,
      archive_capacity: 2000,
      runs: [],
      archived_runs: [],
    };
    vi.mocked(getRunHistory).mockResolvedValue(initial);
    vi.mocked(updateHistorySettings).mockResolvedValue({
      ...initial,
      retention_days: 45,
      capacity: 100,
      auto_archive: true,
    });
    renderStudio('/history');
    fireEvent.change(await screen.findByLabelText('Retention (days)'), { target: { value: '45' } });
    fireEvent.change(screen.getByLabelText('History capacity'), { target: { value: '100' } });
    fireEvent.click(screen.getByRole('checkbox', { name: /Automatically archive/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Save history settings' }));
    expect(await screen.findByText('History settings saved.')).toBeTruthy();
    expect(updateHistorySettings).toHaveBeenCalledWith({
      retention_days: 45,
      capacity: 100,
      auto_archive: true,
    });
  });

  it('imports selected local JSON into archives without running an agent', async () => {
    const initial = {
      capacity: 200,
      retention_days: 90,
      auto_archive: false,
      archive_capacity: 2000,
      runs: [],
      archived_runs: [],
    };
    const bundle = {
      version: 1 as const,
      records: [
        {
          saved_at: '2026-11-28T12:00:00Z',
          prompt: 'Imported prompt',
          run: {
            run_id: 'c'.repeat(32),
            response_format: 'markdown' as const,
            agent: 'diagnostics',
            provider: 'demo' as const,
            model: null,
            status: 'COMPLETED' as const,
            elapsed_ms: 100,
            history_saved: true,
            events: [],
          },
        },
      ],
    };
    vi.mocked(getRunHistory).mockResolvedValue(initial);
    vi.mocked(importArchive).mockResolvedValue(initial);
    renderStudio('/history');
    fireEvent.click(await screen.findByRole('button', { name: 'Archives (0)' }));
    const file = new File([JSON.stringify(bundle)], 'studio-run-archive.json', {
      type: 'application/json',
    });
    Object.defineProperty(file, 'text', { value: async () => JSON.stringify(bundle) });
    fireEvent.change(screen.getByLabelText('Import archive JSON'), { target: { files: [file] } });
    expect(await screen.findByText('Archive imported; identical runs skipped.')).toBeTruthy();
    expect(importArchive).toHaveBeenCalledWith(bundle);
    expect(startPlaygroundRun).not.toHaveBeenCalled();
  });
});
