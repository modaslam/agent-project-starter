import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cancelLiveProgress, getLiveProgress, type LiveProgress } from '../api/client';
import { LiveResponse, PartialResponse } from './LiveResponse';

vi.mock('../api/client', () => ({ getLiveProgress: vi.fn(), cancelLiveProgress: vi.fn() }));
afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});
const progress: LiveProgress = {
  run_id: 'a'.repeat(32),
  surface: 'conversation',
  owner: 'b'.repeat(32),
  member: null,
  status: 'RUNNING',
  response: '**Partial answer**',
  elapsed_ms: 500,
};
function show(owner: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <LiveResponse surface="conversation" owner={owner} />
    </QueryClientProvider>,
  );
}
describe('live response presentation', () => {
  it('renders scoped Markdown and explicit cancellation without exposing other sessions', async () => {
    vi.mocked(getLiveProgress).mockResolvedValue({ active: progress });
    vi.mocked(cancelLiveProgress).mockResolvedValue({
      active: { ...progress, status: 'CANCELLING', response: '' },
    });
    show(progress.owner);
    expect((await screen.findByText('Partial answer')).tagName).toBe('STRONG');
    fireEvent.click(screen.getByRole('button', { name: 'Cancel request' }));
    await waitFor(() => expect(cancelLiveProgress).toHaveBeenCalledWith(progress.run_id));
    expect(await screen.findByText(/Cancellation requested/)).toBeTruthy();
    expect(screen.queryByText('Partial answer')).toBeNull();
  });
  it('does not display progress belonging to another conversation', async () => {
    vi.mocked(getLiveProgress).mockResolvedValue({ active: progress });
    show('c'.repeat(32));
    await waitFor(() => expect(getLiveProgress).toHaveBeenCalled());
    expect(screen.queryByText('Partial answer')).toBeNull();
    expect(screen.queryByRole('button', { name: 'Cancel request' })).toBeNull();
  });
  it('keeps partial structured responses inert until terminal validation', () => {
    render(<PartialResponse response={'{"version":1,"components":['} format="structured" />);
    expect(screen.getByText('Receiving structured response…')).toBeTruthy();
    expect(screen.queryByRole('button')).toBeNull();
  });
});
