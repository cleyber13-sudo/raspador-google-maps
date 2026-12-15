import { useEffect, useState } from 'react';
import axios from 'axios';
import { Eye, XCircle } from 'lucide-react';
import { API_BASE, errorMessage } from './lead';

interface Task {
  id: number;
  type: string;
  status: string;
  progress: number;
  status_message: string | null;
  error: string | null;
  descricao: string;
  total: number;
  created_at: string;
}

const TYPES: Record<string, string> = {
  scrape: 'Varredura', fullflow: 'Fluxo completo', instagram: 'Busca de contatos', enrich: 'IA',
};
const STATUS: Record<string, [string, string]> = {
  pending: ['Na fila', 'text-slate-600 bg-slate-50 border-slate-200'],
  running: ['Rodando', 'text-blue-700 bg-blue-50 border-blue-200'],
  completed: ['Concluída', 'text-emerald-700 bg-emerald-50 border-emerald-200'],
  cancelled: ['Cancelada', 'text-amber-700 bg-amber-50 border-amber-200'],
  failed: ['Falhou', 'text-red-700 bg-red-50 border-red-200'],
};

interface Props {
  onOpen: (taskId: number) => void;
  onCancel: (taskId: number) => Promise<void>;
  onError: (message: string) => void;
}

export default function TasksView({ onOpen, onCancel, onError }: Props) {
  const [tasks, setTasks] = useState<Task[] | null>(null);
  const [refresh, setRefresh] = useState(0);

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const res = await axios.get(`${API_BASE}/tasks`);
        if (active) setTasks(res.data);
      } catch (e) {
        if (active) onError(errorMessage(e, 'Erro ao buscar as tarefas.'));
      }
    };
    load();
    const timer = setInterval(load, 3000);
    return () => { active = false; clearInterval(timer); };
  }, [refresh, onError]);

  if (tasks?.length === 0) {
    return <p className="card-base text-center text-sm text-slate-500 p-10">Nenhuma tarefa ainda.</p>;
  }
  return (
    <div className="card-base !p-0 overflow-x-auto">
      <table className="data-table">
        <thead><tr><th>Tarefa</th><th>Situação</th><th>Andamento</th><th>Leads</th><th>Ações</th></tr></thead>
        <tbody>
          {tasks?.map(task => {
            const [label, color] = STATUS[task.status] || [task.status, ''];
            const active = task.status === 'pending' || task.status === 'running';
            return (
              <tr key={task.id}>
                <td>
                  <div className="font-bold text-slate-900">{TYPES[task.type] || task.type}</div>
                  <div className="text-[11px] text-slate-500">
                    {task.descricao} · {new Date(`${task.created_at.replace(' ', 'T')}Z`).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' })}
                  </div>
                </td>
                <td><span className={`badge-status ${color}`}>{label}{task.status === 'running' && ` ${task.progress}%`}</span></td>
                <td className="text-xs text-slate-600 max-w-md">{task.status === 'failed' ? task.error : task.status_message}</td>
                <td className="text-sm font-bold text-slate-800">{task.total || '-'}</td>
                <td>
                  <div className="flex gap-2">
                    {active && (
                      <button onClick={() => onCancel(task.id).then(() => setRefresh(r => r + 1))} className="btn-secondary px-3 py-1.5 text-xs flex items-center gap-1.5">
                        <XCircle className="w-4 h-4" /> Cancelar
                      </button>
                    )}
                    {!active && task.total > 0 && (
                      <button onClick={() => onOpen(task.id)} className="btn-secondary px-3 py-1.5 text-xs flex items-center gap-1.5">
                        <Eye className="w-4 h-4" /> Ver leads
                      </button>
                    )}
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
