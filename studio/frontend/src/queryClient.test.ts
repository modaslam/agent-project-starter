import { onlineManager } from '@tanstack/react-query';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { createQueryClient } from './queryClient';

afterEach(() => onlineManager.setOnline(true));

describe('Query client', () => {
  it('keeps loading and saving when the computer has no internet connection', async () => {
    onlineManager.setOnline(false);
    const client = createQueryClient();
    const save = vi.fn().mockResolvedValue('saved');
    const timeout = new Promise((_, reject) => {
      setTimeout(() => reject(new Error('Paused while offline')), 500);
    });
    const load = client.fetchQuery({ queryKey: ['local'], queryFn: async () => 'loaded' });
    expect(await Promise.race([load, timeout])).toBe('loaded');
    const mutation = client.getMutationCache().build(client, { mutationFn: save });
    expect(await Promise.race([mutation.execute(undefined), timeout])).toBe('saved');
  });
});
