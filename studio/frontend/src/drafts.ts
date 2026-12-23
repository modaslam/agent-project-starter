import { createContext, useContext, useState } from 'react';

/** Unsent text, kept in memory while Studio is open and never stored on disk. */
export const DraftsContext = createContext(new Map<string, string>());

export function useDraft(key: string, initial = '') {
  const drafts = useContext(DraftsContext);
  const [value, setValue] = useState(() => drafts.get(key) ?? initial);
  function update(next: string) {
    if (next === initial) drafts.delete(key);
    else drafts.set(key, next);
    setValue(next);
  }
  return [value, update] as const;
}
