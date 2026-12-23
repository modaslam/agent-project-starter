import { cleanup, render, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { OpenUIResponse } from './OpenUIResponse';

beforeEach(() => {
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

// KaTeX is overridden to a patched release that OpenUI does not request itself.
it('renders math in OpenUI text', async () => {
  const { container } = render(
    <OpenUIResponse response={'root = Card([text])\ntext = TextContent("$$x^2$$")'} />,
  );
  await waitFor(() => expect(container.querySelector('.katex math msup')).toBeTruthy(), {
    timeout: 10000,
  });
});
