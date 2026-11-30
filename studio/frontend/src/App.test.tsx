import { readFileSync } from 'node:fs';
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import {
  getRunHistory,
  getConversations,
  getConversation,
  getRunRecord,
  startPlaygroundRun,
} from './api/client';
import { setupStudioTests, renderStudio } from './testing/studioTestHarness';

vi.mock('./api/client');
setupStudioTests();

describe('App', () => {
  it('groups interactions before analysis and renders copied run flowcharts without fetching history detail', async () => {
    const thread = {
      id: 'a'.repeat(32),
      agent: 'diagnostics',
      title: 'Example notebook',
      created_at: '2026-11-28T12:00:00Z',
      updated_at: '2026-11-28T12:00:00Z',
      archived: false,
      run_count: 1,
      revision: 'b'.repeat(32),
      runs: [
        {
          saved_at: '2026-11-28T12:00:00Z',
          prompt: 'Saved question',
          run: {
            run_id: 'c'.repeat(32),
            response_format: 'markdown' as const,
            agent: 'diagnostics',
            provider: 'demo' as const,
            model: null,
            status: 'COMPLETED' as const,
            history_saved: true,
            response:
              'Saved response\n\n**Important**\n\n```python\nprint("hello")\n```\n\n![remote](https://example.invalid/tracker.png)\n\n[unsafe](javascript:alert%281%29)\n\n<script>alert(1)</script>',
            elapsed_ms: 100,
            input_tokens: 12,
            output_tokens: 8,
            events: [{ stage: 'finished' as const, elapsed_ms: 100 }],
          },
        },
      ],
    };
    vi.mocked(getConversations).mockResolvedValue({
      threads: [thread],
      capacity: 64,
      run_capacity: 32,
    });
    vi.mocked(getConversation).mockResolvedValue(thread);
    vi.mocked(getRunHistory).mockResolvedValue({
      runs: [],
      archived_runs: [],
      capacity: 200,
      retention_days: 90,
      auto_archive: false,
      archive_capacity: 2000,
    });
    renderStudio('/conversations');
    const nav = screen.getByRole('navigation', { name: 'Main navigation' });
    expect(Array.from(nav.querySelectorAll('a')).map((link) => link.textContent)).toEqual([
      'Overview',
      'Agents',
      'Skills',
      'Organizations',
      'Providers',
      'Import & export',
      'Conversations',
      'Collaboration',
      'Playground',
      'Knowledge',
      'Workflows',
      'Evaluations',
      'History',
      'Analytics',
      'Readiness',
    ]);
    fireEvent.click(await screen.findByRole('button', { name: /Example notebook/ }));
    expect(await screen.findByText('Saved response')).toBeTruthy();
    expect(screen.getByText('Important').tagName).toBe('STRONG');
    expect(screen.getByText('print("hello")').tagName).toBe('CODE');
    expect(screen.getByText('[Image: remote]')).toBeTruthy();
    expect(screen.getByRole('log').querySelector('img, script')).toBeNull();
    expect(screen.getByText('unsafe').tagName).toBe('SPAN');
    expect(screen.queryByText('Input tokens')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Execution details' }));
    expect(
      await screen.findByRole('region', { name: 'Recorded conversation run diagram' }),
    ).toBeTruthy();
    expect(screen.getByRole('button', { name: /Run finished/ })).toBeTruthy();
    expect(getRunRecord).not.toHaveBeenCalled();
    expect(startPlaygroundRun).not.toHaveBeenCalled();
  });

  it('applies one centered chevron and trailing padding to single-select controls', () => {
    render(
      <>
        <style>{readFileSync('src/styles.css', 'utf8')}</style>
        {['form-field', 'filter-field', 'readiness-config'].map((className) => (
          <div className={className} key={className}>
            <select aria-label={className}>
              <option>Example</option>
            </select>
          </div>
        ))}
        <select multiple aria-label="Multiple">
          <option>Example</option>
        </select>
      </>,
    );
    for (const name of ['form-field', 'filter-field', 'readiness-config']) {
      const style = window.getComputedStyle(screen.getByLabelText(name));
      expect(style.appearance).toBe('none');
      expect(style.backgroundPosition).toBe('calc(100% - 12px) 50%');
      expect(style.paddingInlineEnd).toBe('38px');
      expect(style.backgroundImage).toContain('data:image/svg+xml');
    }
    expect(window.getComputedStyle(screen.getByLabelText('Multiple')).appearance).toBe('auto');
  });

  it('renders actual workspace and catalog values', async () => {
    renderStudio();
    expect(await screen.findByRole('heading', { name: 'Your agent workspace' })).toBeTruthy();
    expect(screen.getByText('test-workspace')).toBeTruthy();
    expect(screen.getByText('test-agent')).toBeTruthy();
    expect(screen.getByText('test-model')).toBeTruthy();
  });
});
