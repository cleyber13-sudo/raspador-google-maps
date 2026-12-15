import { useState } from 'react';
import axios from 'axios';
import { CalendarClock, CheckCircle, Save } from 'lucide-react';
import { API_BASE, errorMessage } from './lead';
import type { Lead } from './lead';

interface Props {
  lead: Lead;
  onSaved: (changes: Partial<Lead>) => void;
  onError: (message: string) => void;
}

/** Histórico de contato: última conversa, retorno marcado e anotações. */
export default function ContactPanel({ lead, onSaved, onError }: Props) {
  const [notes, setNotes] = useState(lead.anotacoes || '');
  const [next, setNext] = useState(lead.proximo_contato?.slice(0, 10) || '');
  const [saving, setSaving] = useState(false);
  const changed = notes !== (lead.anotacoes || '') || next !== (lead.proximo_contato?.slice(0, 10) || '');

  const save = async (contacted: boolean) => {
    setSaving(true);
    try {
      const res = await axios.post(`${API_BASE}/leads/contato`, {
        empresa: lead.empresa, telefone: lead.telefone, status: lead.status || 'Novo',
        anotacoes: notes, proximo_contato: next, contatado: contacted,
      });
      onSaved(res.data);
    } catch (e) {
      onError(errorMessage(e, 'Erro ao gravar o contato.'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="md:col-span-3 bg-white p-4 rounded-xl border border-slate-100 shadow-sm">
      <h4 className="text-[10px] font-black uppercase tracking-widest text-slate-400 mb-3 flex items-center gap-2">
        <CalendarClock className="w-3.5 h-3.5" /> Histórico de contato
      </h4>
      <div className="flex flex-wrap gap-4 items-end">
        <label className="flex-1 min-w-[260px] text-xs font-semibold text-slate-500">
          Anotações
          <textarea
            value={notes}
            onChange={e => setNotes(e.target.value)}
            rows={2}
            placeholder="Ex.: falei com a recepção, ligar de novo à tarde"
            className="mt-1 w-full border border-slate-200 rounded-lg p-2 text-sm text-slate-800 font-normal focus:outline-none focus:border-accent/50"
          />
        </label>
        <label className="text-xs font-semibold text-slate-500">
          Falar de novo em
          <input
            type="date"
            value={next}
            onChange={e => setNext(e.target.value)}
            className="mt-1 block border border-slate-200 rounded-lg p-2 text-sm text-slate-800 font-normal focus:outline-none focus:border-accent/50"
          />
        </label>
        <button onClick={() => save(false)} disabled={saving || !changed} className="btn-secondary px-4 py-2 text-xs flex items-center gap-2 disabled:opacity-40">
          <Save className="w-4 h-4" /> Salvar
        </button>
        <button onClick={() => save(true)} disabled={saving} className="btn-primary px-4 py-2 text-xs flex items-center gap-2 disabled:opacity-40">
          <CheckCircle className="w-4 h-4" /> Registrar contato de hoje
        </button>
      </div>
      <p className="text-[11px] text-slate-500 mt-2">
        {lead.ultimo_contato
          ? `Última conversa: ${new Date(lead.ultimo_contato).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' })}`
          : 'Nenhuma conversa registrada.'}
      </p>
    </div>
  );
}
