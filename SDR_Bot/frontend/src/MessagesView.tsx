import { useState } from 'react';
import { Save, Trash2 } from 'lucide-react';
import { DEFAULT_TEMPLATES, fillTemplate, GENERAL } from './lead';
import type { Lead, Templates } from './lead';

const EXAMPLE: Lead = {
  empresa: 'Clínica Exemplo', telefone: '', cidade: 'Fortaleza', nicho: '',
  decisor: 'Ana Souza (Sócio-Administrador)', dores: ['Poucos agendamentos pela internet'],
};

interface Props {
  templates: Templates;
  nicho: string;
  onChange: (templates: Templates) => void;
}

/** Modelos de mensagem do WhatsApp: um geral e um por nicho. */
export default function MessagesView({ templates, nicho, onChange }: Props) {
  const [selected, setSelected] = useState(GENERAL);
  const [text, setText] = useState(templates[GENERAL]);
  const [newNicho, setNewNicho] = useState(nicho);

  const open = (key: string, source = templates) => {
    setSelected(key);
    setText(source[key] ?? source[GENERAL]);
  };
  const remove = () => {
    const rest = { ...templates };
    delete rest[selected];
    onChange(rest);
    open(GENERAL, rest);
  };
  const addKey = newNicho.toLowerCase().trim();

  return (
    <div className="card-base p-6 max-w-3xl">
      <h3 className="text-lg font-bold text-slate-900 mb-1">Mensagens do WhatsApp</h3>
      <p className="text-sm text-slate-500 mb-4">
        A geral vale para todos os leads, menos os nichos que tiverem mensagem própria. Ficam salvas neste navegador.
      </p>
      <div className="flex flex-wrap gap-2 mb-4">
        {[...new Set([...Object.keys(templates), selected])].map(key => (
          <button
            key={key}
            onClick={() => open(key)}
            className={`px-3 py-1.5 rounded-lg text-xs font-bold border ${key === selected ? 'bg-accent text-white border-accent' : 'bg-white text-slate-600 border-slate-200 hover:border-accent/40'}`}
          >
            {key || 'Geral'}
          </button>
        ))}
      </div>
      <textarea
        aria-label="Texto da mensagem"
        value={text}
        onChange={e => setText(e.target.value)}
        rows={5}
        className="w-full border border-slate-200 rounded-lg p-3 text-sm text-slate-800 focus:outline-none focus:border-accent/50"
      />
      <p className="text-xs text-slate-500 mt-2">
        Campos: <b>[Empresa]</b>, <b>[Cidade]</b>, <b>[Decisor]</b> (primeiro nome) e <b>[Dor]</b> (sugerida pela IA: confira antes de enviar).
        O que estiver junto, dentro dos colchetes, some quando não há o dado: <b>Olá[, Decisor]!</b> vira "Olá, Ana!" ou "Olá!".
      </p>
      <div className="mt-4 p-3 rounded-lg bg-emerald-50 border border-emerald-100 text-sm text-slate-800 whitespace-pre-wrap">
        {fillTemplate(text, EXAMPLE)}
      </div>
      <div className="flex flex-wrap items-center gap-2 mt-4">
        <button
          onClick={() => onChange({ ...templates, [selected]: text.trim() })}
          disabled={!text.trim() || text === templates[selected]}
          className="btn-primary px-4 py-2 text-xs flex items-center gap-2 disabled:opacity-40"
        >
          <Save className="w-4 h-4" /> Salvar mensagem
        </button>
        {selected !== GENERAL && (
          <button onClick={remove} className="btn-secondary px-4 py-2 text-xs flex items-center gap-2">
            <Trash2 className="w-4 h-4" /> Excluir
          </button>
        )}
        {selected === GENERAL && text !== DEFAULT_TEMPLATES[GENERAL] && (
          <button onClick={() => setText(DEFAULT_TEMPLATES[GENERAL])} className="btn-secondary px-4 py-2 text-xs">Usar o texto original</button>
        )}
        <div className="flex gap-2 ml-auto">
          <input
            aria-label="Nicho da nova mensagem"
            value={newNicho}
            onChange={e => setNewNicho(e.target.value)}
            placeholder="Nicho"
            className="border border-slate-200 rounded-lg px-3 py-2 text-xs text-slate-800 focus:outline-none focus:border-accent/50"
          />
          <button onClick={() => open(addKey)} disabled={!addKey} className="btn-secondary px-4 py-2 text-xs disabled:opacity-40">Criar para o nicho</button>
        </div>
      </div>
    </div>
  );
}
