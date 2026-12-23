import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const page = readFileSync('index.html', 'utf8');
const styles = readFileSync('node_modules/@openuidev/react-ui/dist/styles/index.css', 'utf8');

describe('OpenUI theme', () => {
  it('stays light when the system prefers dark, like the rest of Studio', () => {
    const root = new DOMParser().parseFromString(page, 'text/html').documentElement;
    const dark = styles.match(/@media\s*\(prefers-color-scheme:\s*dark\)\s*\{\s*([^{]+)\{/);
    if (!dark?.[1]) throw new Error('OpenUI dark theme rule not found; review the package upgrade');
    expect(root.matches(dark[1].trim())).toBe(false);
  });
});
