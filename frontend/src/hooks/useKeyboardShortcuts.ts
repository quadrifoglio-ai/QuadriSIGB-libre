import { useEffect, useRef } from "react";

export type ShortcutHandler = (e: KeyboardEvent) => void;

export interface ShortcutDefinition {
  combo: string;
  label: string;
  handler: ShortcutHandler;
  when?: () => boolean;
}

function isTypingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tag = target.tagName;
  if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return true;
  if (target.isContentEditable) return true;
  return false;
}

function normalizeCombo(e: KeyboardEvent): string {
  const parts: string[] = [];
  if (e.ctrlKey || e.metaKey) parts.push("mod");
  if (e.altKey) parts.push("alt");
  if (e.shiftKey) parts.push("shift");
  const key = e.key.length === 1 ? e.key.toLowerCase() : e.key;
  parts.push(key);
  return parts.join("+");
}

function normalizeDefinition(combo: string): string {
  return combo
    .toLowerCase()
    .split("+")
    .map((p) => p.trim())
    .map((p) => (p === "ctrl" || p === "cmd" || p === "meta" ? "mod" : p))
    .join("+");
}

export function useKeyboardShortcuts(
  shortcuts: ShortcutDefinition[],
  options: { allowInTypingTarget?: boolean } = {},
) {
  const ref = useRef(shortcuts);
  ref.current = shortcuts;

  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      const combo = normalizeCombo(e);
      for (const s of ref.current) {
        if (normalizeDefinition(s.combo) !== combo) continue;
        if (!options.allowInTypingTarget && isTypingTarget(e.target)) {
          const isGlobal = s.combo.toLowerCase().includes("mod") || s.combo.toLowerCase().includes("f");
          if (!isGlobal) continue;
        }
        if (s.when && !s.when()) continue;
        e.preventDefault();
        s.handler(e);
        return;
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [options.allowInTypingTarget]);
}

const registry = new Map<string, ShortcutDefinition>();
const listeners = new Set<() => void>();

export function registerShortcut(id: string, def: ShortcutDefinition) {
  registry.set(id, def);
  listeners.forEach((l) => l());
}

export function unregisterShortcut(id: string) {
  registry.delete(id);
  listeners.forEach((l) => l());
}

export function getRegisteredShortcuts(): Array<[string, ShortcutDefinition]> {
  return Array.from(registry.entries());
}

export function subscribeShortcuts(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
