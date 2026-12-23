import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const page = readFileSync('index.html', 'utf8');
const styles = readFileSync('node_modules/@openuidev/react-ui/dist/styles/index.css', 'utf8');

const studio = readFileSync('src/styles.css', 'utf8');

function luminance(hex: string) {
  const channels = [1, 3, 5].map((start) => {
    const value = Number.parseInt(hex.slice(start, start + 2), 16) / 255;
    return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * (channels[0] ?? 0) + 0.7152 * (channels[1] ?? 0) + 0.0722 * (channels[2] ?? 0);
}

describe('Form fields', () => {
  it('have borders that meet the 3:1 contrast guideline on the page background', () => {
    const field = studio.match(/--field: (#[0-9a-f]{6});/)?.[1];
    const canvas = studio.match(/--canvas: (#[0-9a-f]{6});/)?.[1];
    if (!field || !canvas) throw new Error('Color tokens not found');
    expect((luminance(canvas) + 0.05) / (luminance(field) + 0.05)).toBeGreaterThanOrEqual(3);
    expect(studio).toMatch(
      /\.form-field :is\(input, select, textarea\) \{\s*border: 1px solid var\(--field\);/,
    );
  });
});

describe('OpenUI theme', () => {
  it('stays light when the system prefers dark, like the rest of Studio', () => {
    const root = new DOMParser().parseFromString(page, 'text/html').documentElement;
    const dark = styles.match(/@media\s*\(prefers-color-scheme:\s*dark\)\s*\{\s*([^{]+)\{/);
    if (!dark?.[1]) throw new Error('OpenUI dark theme rule not found; review the package upgrade');
    expect(root.matches(dark[1].trim())).toBe(false);
  });
});
