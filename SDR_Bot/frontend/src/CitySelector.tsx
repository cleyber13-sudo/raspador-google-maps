import { useEffect, useMemo, useRef, useState } from 'react';
import { Building2, Landmark, MapPin, Plus, Trash2, X } from 'lucide-react';

export type Local = { cidade: string; uf: string };
type Cidade = [nome: string, uf: string, populacao: number, capital: 0 | 1];

const plain = (s: string) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().trim();
const keyOf = (l: Local) => `${plain(l.cidade)}|${l.uf}`;
const formatPop = (n: number) =>
  n >= 1_000_000 ? `${(n / 1_000_000).toLocaleString('pt-BR', { maximumFractionDigits: 1 })} mi` : `${Math.round(n / 1000)} mil`;

const GRANDES = [500_000, 300_000, 200_000, 100_000];

let cache: Promise<Cidade[]> | null = null;
const loadCidades = () => (cache ??= fetch('/cidades.json').then(r => r.json()).catch(() => { cache = null; return []; }));

export default function CitySelector({ value, onChange }: { value: Local[]; onChange: (v: Local[]) => void }) {
  const [cidades, setCidades] = useState<Cidade[]>([]);
  const [query, setQuery] = useState('');
  const [open, setOpen] = useState(false);
  const [highlight, setHighlight] = useState(0);
  const boxRef = useRef<HTMLDivElement>(null);

  useEffect(() => { loadCidades().then(setCidades); }, []);
  useEffect(() => {
    const close = (e: MouseEvent) => { if (!boxRef.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, []);

  const selected = useMemo(() => new Set(value.map(keyOf)), [value]);

  const matches = useMemo(() => {
    const q = plain(query);
    if (!q) return [];
    const search = (nome: string, uf?: string) => cidades
      .filter(c => plain(c[0]).startsWith(nome) || (nome.length > 2 && plain(c[0]).includes(nome)))
      .filter(c => !uf || c[1].toLowerCase() === uf)
      .sort((a, b) => Number(plain(b[0]).startsWith(nome)) - Number(plain(a[0]).startsWith(nome)))
      .slice(0, 8);
    // "recife pe" / "recife - pe": a sigla no fim filtra o estado; "são pa" continua sendo o começo do nome
    const comUf = q.match(/^(.+?)\s*[-/,]?\s+([a-z]{2})$/) || q.match(/^(.+?)\s*[-/,]\s*([a-z]{2})$/);
    const porUf = comUf ? search(comUf[1], comUf[2]) : [];
    return porUf.length ? porUf : search(q);
  }, [cidades, query]);

  const add = (novas: Local[]) => {
    const todas = [...value];
    const vistos = new Set(selected);
    for (const l of novas) if (!vistos.has(keyOf(l))) { vistos.add(keyOf(l)); todas.push(l); }
    onChange(todas);
  };
  const pick = (c: Cidade) => { add([{ cidade: c[0], uf: c[1] }]); setQuery(''); setHighlight(0); };
  const remove = (l: Local) => onChange(value.filter(v => keyOf(v) !== keyOf(l)));

  const capitais = cidades.filter(c => c[3]);
  const grandes = (min: number) => cidades.filter(c => !c[3] && c[2] >= min);
  const toLocais = (lista: Cidade[]) => lista.map(c => ({ cidade: c[0], uf: c[1] }));
  const faltam = (lista: Cidade[]) => lista.filter(c => !selected.has(keyOf({ cidade: c[0], uf: c[1] }))).length;

  return (
    <div className="w-full space-y-3" ref={boxRef}>
      <div className="relative">
        <MapPin className="absolute left-4 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
        <input
          placeholder={value.length ? 'Adicionar outra cidade...' : 'Digite a cidade (o estado vem junto)'}
          value={query}
          onChange={e => { setQuery(e.target.value); setOpen(true); setHighlight(0); }}
          onFocus={() => setOpen(true)}
          onKeyDown={e => {
            if (e.key === 'ArrowDown') { e.preventDefault(); setHighlight(h => Math.min(h + 1, matches.length - 1)); }
            else if (e.key === 'ArrowUp') { e.preventDefault(); setHighlight(h => Math.max(h - 1, 0)); }
            else if (e.key === 'Enter' && matches[highlight]) { e.preventDefault(); pick(matches[highlight]); }
            else if (e.key === 'Backspace' && !query && value.length) remove(value[value.length - 1]);
            else if (e.key === 'Escape') setOpen(false);
          }}
          className="w-full bg-slate-50/50 hover:bg-slate-50 border border-slate-100 h-14 pl-11 pr-4 rounded-xl text-sm focus:border-accent/40 outline-none transition-all font-semibold text-slate-800"
        />
        {open && matches.length > 0 && (
          <ul className="absolute z-50 mt-2 w-full bg-white border border-slate-200 rounded-xl shadow-xl overflow-hidden">
            {matches.map((c, i) => {
              const ja = selected.has(keyOf({ cidade: c[0], uf: c[1] }));
              return (
                <li
                  key={`${c[0]}-${c[1]}`}
                  onMouseDown={e => { e.preventDefault(); if (!ja) pick(c); }}
                  onMouseEnter={() => setHighlight(i)}
                  className={`flex items-center justify-between px-4 py-2.5 text-sm cursor-pointer ${i === highlight ? 'bg-accent-light' : ''} ${ja ? 'opacity-40 cursor-default' : ''}`}
                >
                  <span className="font-semibold text-slate-800">
                    {c[0]} <span className="text-accent font-bold ml-1">{c[1]}</span>
                    {c[3] === 1 && <span className="ml-2 text-[10px] font-black uppercase tracking-wider text-amber-600 bg-amber-50 px-1.5 py-0.5 rounded">capital</span>}
                  </span>
                  <span className="text-xs text-slate-400">{ja ? 'já adicionada' : `${formatPop(c[2])} hab.`}</span>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[11px] font-black uppercase tracking-[0.12em] text-slate-400 mr-1">Adicionar</span>
        <button
          type="button"
          onClick={() => add(toLocais(capitais))}
          disabled={!capitais.length || !faltam(capitais)}
          className="inline-flex items-center gap-1.5 text-xs font-bold px-3 py-1.5 rounded-lg border border-amber-200 bg-amber-50 text-amber-700 hover:bg-amber-100 disabled:opacity-40 transition-colors"
        >
          <Landmark className="w-3.5 h-3.5" /> Todas as capitais ({capitais.length || 27})
        </button>
        {GRANDES.map(min => {
          const lista = grandes(min);
          return (
            <button
              key={min}
              type="button"
              onClick={() => add(toLocais(lista))}
              disabled={!lista.length || !faltam(lista)}
              title={`Cidades que não são capitais, com ${formatPop(min)} habitantes ou mais (Censo 2022)`}
              className="inline-flex items-center gap-1.5 text-xs font-bold px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-slate-600 hover:border-accent/40 hover:text-accent disabled:opacity-40 transition-colors"
            >
              <Building2 className="w-3.5 h-3.5" /> +{formatPop(min)} hab. ({lista.length})
            </button>
          );
        })}
        {value.length > 0 && (
          <button
            type="button"
            onClick={() => onChange([])}
            className="ml-auto inline-flex items-center gap-1.5 text-xs font-bold px-3 py-1.5 rounded-lg text-slate-400 hover:text-danger hover:bg-red-50 transition-colors"
          >
            <Trash2 className="w-3.5 h-3.5" /> Limpar
          </button>
        )}
      </div>

      {value.length > 0 ? (
        <div className="rounded-xl border border-slate-100 bg-slate-50/60 p-3">
          <p className="text-[11px] font-black uppercase tracking-[0.12em] text-slate-500 mb-2">
            {value.length} {value.length === 1 ? 'cidade' : 'cidades'} na fila
            {value.length > 1 && <span className="normal-case tracking-normal font-semibold text-slate-400"> · varridas uma de cada vez, na ordem abaixo</span>}
          </p>
          <div className="flex flex-wrap gap-1.5 max-h-36 overflow-y-auto pr-1">
            {value.map(l => (
              <span key={keyOf(l)} className="inline-flex items-center gap-1 pl-2.5 pr-1 py-1 rounded-lg bg-white border border-slate-200 text-xs font-semibold text-slate-700 shadow-sm">
                {l.cidade} <span className="text-accent font-bold">{l.uf}</span>
                <button type="button" onClick={() => remove(l)} aria-label={`Remover ${l.cidade}`} className="p-0.5 rounded hover:bg-red-50 hover:text-danger text-slate-400">
                  <X className="w-3 h-3" />
                </button>
              </span>
            ))}
          </div>
        </div>
      ) : (
        <p className="text-xs text-slate-400 flex items-center gap-1.5"><Plus className="w-3.5 h-3.5" /> Escolha uma ou várias cidades, ou use um dos atalhos acima.</p>
      )}
    </div>
  );
}
