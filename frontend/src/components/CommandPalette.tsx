import { useEffect, useState, useMemo } from "react";
import { useNavigate } from "react-router-dom";
import { Command } from "cmdk";
import { Search, ArrowRight, Keyboard } from "lucide-react";
import { GROUPS, STANDALONE_BASE, type NavItem } from "./Layout";
import {
  getRegisteredShortcuts,
  subscribeShortcuts,
  type ShortcutDefinition,
} from "../hooks/useKeyboardShortcuts";

interface FlatCommand {
  id: string;
  label: string;
  group: string;
  to?: string;
  action?: () => void;
  icon?: any;
  keywords?: string[];
}

// Un agent cherche « aide » et non « documentation », « prêt » et non « circulation ».
// Ces synonymes rejoignent les mots-clés de l'entrée, que la palette interroge.
const SYNONYMES: Record<string, string[]> = {
  "documentation.fonctionnel": ["aide", "manuel", "mode d'emploi", "documentation"],
  "documentation.technique": ["aide", "manuel", "documentation", "api"],
  "documentation.licence": ["licence", "agpl", "droits", "code source"],
  "support.tickets": ["aide", "assistance", "incident", "problème", "bug"],
};

function flattenNavigation(): FlatCommand[] {
  const list: FlatCommand[] = [];
  for (const item of STANDALONE_BASE) {
    list.push({
      id: `nav-${item.to}`,
      label: item.label,
      group: "Navigation",
      to: item.to,
      icon: item.icon,
    });
  }
  for (const g of GROUPS) {
    for (const item of g.items) {
      if (item._external) continue;
      list.push({
        id: `nav-${g.label}-${item.to}`,
        label: `${g.label} › ${item.label}`,
        group: "Navigation",
        to: item.to,
        icon: item.icon,
        keywords: [g.label, item.label, item.key || "", ...(SYNONYMES[item.key || ""] ?? [])],
      });
    }
  }
  return list;
}


const strip = (value: string, search: string) => {
  const norm = (t: string) => t.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
  return norm(value).includes(norm(search)) ? 1 : 0;
};
let _openSetter: ((v: boolean) => void) | null = null;

export function openCommandPalette() {
  _openSetter?.(true);
}

export default function CommandPalette() {
  const [open, setOpen] = useState(false);

  useEffect(() => { _openSetter = setOpen; return () => { _openSetter = null; }; }, []);
  const [query, setQuery] = useState("");
  const navigate = useNavigate();

  const [shortcuts, setShortcuts] = useState<Array<[string, ShortcutDefinition]>>(
    getRegisteredShortcuts(),
  );

  useEffect(() => {
    const unsub = subscribeShortcuts(() => setShortcuts(getRegisteredShortcuts()));
    return unsub;
  }, []);

  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen((o) => !o);
      }
      if (e.key === "Escape" && open) {
        setOpen(false);
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [open]);

  const commands = useMemo(flattenNavigation, []);

  const runCommand = (cmd: FlatCommand) => {
    setOpen(false);
    setQuery("");
    if (cmd.to) navigate(cmd.to);
    else if (cmd.action) cmd.action();
  };

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-[200] bg-black/50 flex items-start justify-center pt-24"
      onClick={() => setOpen(false)}
    >
      <div
        className="bg-white rounded-xl shadow-2xl w-full max-w-xl mx-4 overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <Command label="Palette de commandes" shouldFilter filter={strip}>
          <div className="flex items-center gap-2 px-4 py-3 border-b border-gray-200">
            <Search size={18} className="text-gray-400 shrink-0" />
            <Command.Input
              autoFocus
              value={query}
              onValueChange={setQuery}
              placeholder="Rechercher une page, une action…"
              className="flex-1 bg-transparent outline-none text-sm placeholder:text-gray-400"
            />
            <kbd className="text-xs text-gray-400 font-mono border border-gray-200 rounded px-1.5 py-0.5">
              Esc
            </kbd>
          </div>

          <Command.List className="max-h-96 overflow-y-auto py-2">
            <Command.Empty className="px-4 py-6 text-sm text-gray-400 text-center">
              Aucun résultat.
            </Command.Empty>

            {shortcuts.length > 0 && (
              <Command.Group
                heading="Raccourcis de la page"
                className="text-xs text-gray-500 uppercase tracking-wide px-3 pt-1 pb-1"
              >
                {shortcuts.map(([id, s]) => (
                  <Command.Item
                    key={id}
                    value={`${s.label} ${s.combo}`}
                    onSelect={() => {
                      setOpen(false);
                      setQuery("");
                      const fakeEvent = new KeyboardEvent("keydown");
                      s.handler(fakeEvent);
                    }}
                    className="flex items-center gap-3 px-3 py-2 text-sm rounded-lg cursor-pointer data-[selected=true]:bg-primary/10"
                  >
                    <Keyboard size={16} className="text-gray-400 shrink-0" />
                    <span className="flex-1 text-gray-900">{s.label}</span>
                    <kbd className="text-xs font-mono text-gray-500 border border-gray-200 rounded px-1.5 py-0.5">
                      {s.combo}
                    </kbd>
                  </Command.Item>
                ))}
              </Command.Group>
            )}

            <Command.Group
              heading="Navigation"
              className="text-xs text-gray-500 uppercase tracking-wide px-3 pt-2 pb-1"
            >
              {commands.map((cmd) => {
                const Icon = cmd.icon;
                return (
                  <Command.Item
                    key={cmd.id}
                    value={`${cmd.label} ${(cmd.keywords || []).join(" ")}`}
                    onSelect={() => runCommand(cmd)}
                    className="flex items-center gap-3 px-3 py-2 text-sm rounded-lg cursor-pointer data-[selected=true]:bg-primary/10"
                  >
                    {Icon && <Icon size={16} className="text-gray-400 shrink-0" />}
                    <span className="flex-1 text-gray-900">{cmd.label}</span>
                    <ArrowRight size={14} className="text-gray-300 shrink-0" />
                  </Command.Item>
                );
              })}
            </Command.Group>
          </Command.List>

          <div className="flex items-center justify-between px-4 py-2 border-t border-gray-100 bg-gray-50 text-xs text-gray-500">
            <span className="flex items-center gap-1.5">
              <kbd className="font-mono border border-gray-200 rounded px-1.5 py-0.5 bg-white">↑↓</kbd>
              naviguer
              <kbd className="font-mono border border-gray-200 rounded px-1.5 py-0.5 bg-white ml-2">↵</kbd>
              ouvrir
            </span>
            <span>Ctrl+K pour rouvrir</span>
          </div>
        </Command>
      </div>
    </div>
  );
}
