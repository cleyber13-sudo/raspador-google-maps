import React, { useState, useEffect, useCallback } from 'react';
import { Search, MapPin, Download, AlertCircle, Loader2, Target, Zap, Activity, User, ChevronLeft, ChevronRight, ChevronDown, ChevronUp, Users, Tag, Globe, CheckCircle, Database, ListChecks, MessageSquare, CalendarClock, XCircle, LogOut } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import axios from 'axios';
import { API_BASE, downloadExcel, errorMessage, formatCnpj, formatDay, formatPhone, hasComplaint, isSameLead, known, loadTemplates, phoneDigits, saveTemplates, whatsappLink } from './lead';
import type { Lead, Templates } from './lead';
import ContactPanel from './ContactPanel';
import MessagesView from './MessagesView';
import TasksView from './TasksView';
import CitySelector from './CitySelector';
import type { Local } from './CitySelector';

type View = 'dashboard' | 'history' | 'tasks' | 'messages';
const PARTIAL_TASKS = ['enrich', 'instagram']; // devolvem só os leads enviados

/** Junta o resultado de uma tarefa parcial aos leads da tela, sem tocar no que o usuário escreveu. */
const mergeLeads = (current: Lead[], updated: Lead[]): Lead[] => current.map(original => {
  const found = updated.find(u => isSameLead(original, u));
  if (!found) return original;
  const { status, ultimo_contato, proximo_contato, anotacoes } = original;
  return { ...original, ...found, status, ultimo_contato, proximo_contato, anotacoes, _telefone_anterior: undefined };
});

// Sem os campos calculados: "_telefone_anterior" de uma busca antiga atrapalharia a próxima junção
const toPayload = (leads: Lead[]) => leads.map(lead =>
  Object.fromEntries(Object.entries(lead).filter(([key]) => !key.startsWith('_'))));

const isLocalDayDue = (day?: string | null): boolean => {
  if (!day) return false;
  const now = new Date();
  const today = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
  return day.slice(0, 10) <= today;
};

export default function App({ usuario = null, onLogout }: { usuario?: string | null; onLogout?: () => void }) {
  const [nicho, setNicho] = useState('Clinica Odontologica');
  const [cidade, setCidade] = useState('Fortaleza');
  const [bairros, setBairros] = useState('');
  const [bairrosAuto, setBairrosAuto] = useState(false);
  const [estado, setEstado] = useState('CE');
  // Cidades da varredura (cada uma com o seu estado); ficam salvas no navegador
  const [locais, setLocais] = useState<Local[]>(() => {
    try { return JSON.parse(localStorage.getItem('raspador_cidades') || '') as Local[]; }
    catch { return [{ cidade: 'Fortaleza', uf: 'CE' }]; }
  });
  const [pausa, setPausa] = useState(30);
  const [pularFeitas, setPularFeitas] = useState(true);
  useEffect(() => { localStorage.setItem('raspador_cidades', JSON.stringify(locais)); }, [locais]);
  const [volume, setVolume] = useState(50);
  const [delay] = useState(4.0);
  const [modoDetalhado, setModoDetalhado] = useState(false);
  const [status, setStatus] = useState<'idle' | 'running' | 'done' | 'error'>('idle');
  const [taskId, setTaskId] = useState<number | null>(null);
  const [leads, setLeads] = useState<Lead[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [templates, setTemplates] = useState<Templates>(loadTemplates);
  const [progress, setProgress] = useState(0);
  const [statusMessage, setStatusMessage] = useState('');
  const [currentPage, setCurrentPage] = useState(1);
  const [searchTerm, setSearchTerm] = useState('');
  const [sortByScore, setSortByScore] = useState(true);
  const [onlyReturns, setOnlyReturns] = useState(false);
  const [reason, setReason] = useState('');
  const [expandedLeadId, setExpandedLeadId] = useState<string | null>(null);
  const [activeView, setActiveView] = useState<View>('dashboard');
  const [isExporting, setIsExporting] = useState(false);
  const ITEMS_PER_PAGE = 50;

  const watchTask = useCallback((id: number, message = 'Na fila...') => {
    setError(null);
    setProgress(0);
    setStatusMessage(message);
    setStatus('running');
    setTaskId(id);
  }, []);

  // Ao abrir a página, volta a acompanhar a tarefa que estiver rodando
  useEffect(() => {
    axios.get(`${API_BASE}/tasks`).then(res => {
      const running = res.data.find((t: { status: string }) => t.status === 'running');
      if (running) watchTask(running.id, running.status_message);
    }).catch(() => undefined); // servidor fora do ar: o aviso aparece quando o usuário agir
  }, [watchTask]);

  useEffect(() => {
    if (taskId === null) return;
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try {
        const { data: task } = await axios.get(`${API_BASE}/tasks/${taskId}`);
        if (!active) return;
        setStatusMessage(task.status_message || '');
        setProgress(task.progress || 0);
        if (task.status !== 'pending' && task.status !== 'running') {
          const isPartial = PARTIAL_TASKS.includes(task.type);
          setLeads(prev => isPartial && prev.length > 0 ? mergeLeads(prev, task.results) : isPartial || task.results.length > 0 ? task.results : prev);
          if (task.error) setError(task.error);
          setStatus(task.error ? 'error' : 'done');
          setProgress(0);
          setTaskId(null);
          return;
        }
      } catch (e) {
        console.error('Erro ao acompanhar a tarefa', e);
      }
      if (active) timer = setTimeout(poll, 3000);
    };
    poll();
    return () => { active = false; clearTimeout(timer); };
  }, [taskId]);

  const startTask = async (type: 'scrape' | 'fullflow' | 'instagram' | 'enrich', payload: object) => {
    try {
      setError(null);
      const res = await axios.post(`${API_BASE}/${type}`, payload);
      if (!PARTIAL_TASKS.includes(type)) {
        setLeads([]);
        setCurrentPage(1);
      }
      watchTask(res.data.task_id);
    } catch (e) {
      setError(errorMessage(e, 'Erro ao conectar com o servidor.'));
      setStatus('error');
    }
  };

  const resumoLocais = locais.length === 1 ? `${locais[0].cidade} - ${locais[0].uf}` : `${locais.length} cidades`;
  const searchPayload = () => ({
    nicho, locais, cidade: resumoLocais, bairros: locais.length > 1 ? '' : bairros, bairros_auto: bairrosAuto,
    volume, delay, modo_rapido: !modoDetalhado, pausa, pular_feitas: pularFeitas,
  });
  const canSearch = () => {
    if (!nicho.trim() || locais.length === 0) {
      setError('Informe o nicho e escolha pelo menos uma cidade.');
      return false;
    }
    return true;
  };
  const startScrape = () => { if (canSearch()) startTask('scrape', searchPayload()); };
  const startFullFlow = () => { if (canSearch()) startTask('fullflow', searchPayload()); };

  const enrichLeads = () => {
    const pending = leads.filter(l => !l.dores?.length);
    if (pending.length === 0) {
      setError('Todos os leads atuais já possuem dados de enriquecimento.');
      return;
    }
    startTask('enrich', { leads: toPayload(pending) });
  };

  const findContacts = () => {
    const pending = leads.filter(l =>
      !known(l.instagram) || (known(l.website) && (!known(l.email) || !l.cnpj)) || l.tipo_tel !== 'Celular');
    if (pending.length === 0) {
      setError('Todos os leads atuais já têm os contatos completos.');
      return;
    }
    startTask('instagram', { leads: toPayload(pending) });
  };

  const cancelTask = useCallback(async (id: number) => {
    try {
      await axios.post(`${API_BASE}/tasks/${id}/cancel`);
    } catch (e) {
      setError(errorMessage(e, 'Erro ao cancelar a tarefa.'));
    }
  }, []);

  const openTask = async (id: number) => {
    try {
      const res = await axios.get(`${API_BASE}/tasks/${id}`);
      setLeads(res.data.results);
      setStatusMessage(res.data.status_message || '');
      setStatus('done');
      setCurrentPage(1);
      setActiveView('dashboard');
    } catch (e) {
      setError(errorMessage(e, 'Erro ao abrir a tarefa.'));
    }
  };

  const historyParams = () => onlyReturns ? { retornos: 1 } : { nicho, cidade, estado };

  const fetchHistory = async () => {
    try {
      setStatus('running');
      setError(null);
      setStatusMessage('Buscando no banco...');
      const res = await axios.get(`${API_BASE}/leads`, { params: historyParams() });
      setLeads(res.data);
      setStatusMessage('');
      setCurrentPage(1);
      setStatus('done');
    } catch (e) {
      setError(errorMessage(e, 'Erro ao buscar histórico no banco.'));
      setStatus('error');
    }
  };

  const changeLead = (lead: Lead, changes: Partial<Lead>) =>
    setLeads(prev => prev.map(l =>
      l.empresa === lead.empresa && l.telefone === lead.telefone ? { ...l, ...changes } : l));

  const updateLeadStatus = async (lead: Lead, newStatus: string) => {
    try {
      await axios.post(`${API_BASE}/leads/status`, {
        empresa: lead.empresa,
        telefone: lead.telefone,
        status: newStatus
      });
      changeLead(lead, { status: newStatus });
    } catch (e) {
      setError(errorMessage(e, 'Erro ao atualizar status no banco.'));
    }
  };

  const researchLead = (lead: Lead) => {
    const query = encodeURIComponent(`${lead.empresa || ''} ${lead.cidade || ''}`);
    window.open(`https://www.google.com/search?q=${query}`, '_blank');
  };

  const reasons = [...new Set(leads.flatMap(l => l._motivos || []))].sort();
  const filteredLeads = leads.filter(lead => {
    if (reason && !lead._motivos?.includes(reason)) return false;
    const term = searchTerm.toLowerCase().trim();
    if (!term) return true;

    const e_nome = (lead.empresa || '').toLowerCase();
    const e_cidade = (lead.cidade || '').toLowerCase();
    const e_nicho = (lead.nicho || '').toLowerCase();

    return e_nome.includes(term) || e_cidade.includes(term) || e_nicho.includes(term);
  });

  if (sortByScore) filteredLeads.sort((a, b) => (b._pontuacao ?? 0) - (a._pontuacao ?? 0));

  const totalPages = Math.ceil(filteredLeads.length / ITEMS_PER_PAGE) || 1;
  const paginatedLeads = filteredLeads.slice((currentPage - 1) * ITEMS_PER_PAGE, currentPage * ITEMS_PER_PAGE);

  const exportToExcel = async () => {
    // Se estiver no dashboard só com extrações temporárias, usa o leads do state
    if (activeView === 'dashboard') {
      if (leads.length === 0) return;
      try {
        setIsExporting(true);
        await downloadExcel(leads, nicho);
      } catch (e) {
        setError(errorMessage(e, 'Não foi possível gerar a planilha.'));
      } finally {
        setIsExporting(false);
      }
      return;
    }

    // Se estiver no history de busca, faz fetch do banco todo para o nicho/cidade
    try {
      setIsExporting(true);
      const res = await axios.get(`${API_BASE}/export`, {
        params: historyParams()
      });
      if (res.data && res.data.length > 0) {
        await downloadExcel(res.data, onlyReturns ? 'retornos' : nicho);
      } else {
        setError("Nenhum dado encontrado para exportação no banco de dados.");
      }
    } catch (e) {
      setError(errorMessage(e, 'Erro ao tentar buscar base completa para exportação.'));
    } finally {
      setIsExporting(false);
    }
  };

  return (
    <div className="min-h-screen flex bg-background text-slate-800 font-sans">
      <aside className="hidden md:flex flex-col w-64 bg-white border-r border-slate-200 shrink-0 h-screen sticky top-0 z-50">
        <div className="p-8 border-b border-slate-100 flex items-center gap-3">
          <div className="w-10 h-10 bg-accent rounded-xl flex items-center justify-center shadow-lg shadow-accent/20">
            <Activity className="w-6 h-6 text-white" />
          </div>
          <h1 className="text-xl font-black tracking-tight text-slate-900 italic">SDR<span className="text-accent ml-1">BOT</span></h1>
        </div>

        <nav className="flex-1 p-4 space-y-2 mt-4">
          <div className={`sidebar-link ${activeView === 'dashboard' ? 'active' : ''}`} onClick={() => setActiveView('dashboard')}>
            <Target className="w-5 h-5" />
            <span>Dashboard</span>
          </div>
          <div className={`sidebar-link ${activeView === 'history' ? 'active' : ''}`} onClick={() => setActiveView('history')}>
            <Database className="w-5 h-5" />
            <span>Consultar Leads</span>
          </div>
          <div className={`sidebar-link ${activeView === 'tasks' ? 'active' : ''}`} onClick={() => setActiveView('tasks')}>
            <ListChecks className="w-5 h-5" />
            <span>Tarefas</span>
          </div>
          <div className={`sidebar-link ${activeView === 'messages' ? 'active' : ''}`} onClick={() => setActiveView('messages')}>
            <MessageSquare className="w-5 h-5" />
            <span>Mensagens</span>
          </div>
        </nav>

        <div className="p-5 border-t border-slate-100">
          <div className="bg-slate-50 border border-slate-100 p-4 rounded-xl">
            <p className="text-[10px] uppercase tracking-[0.2em] text-slate-500 font-black mb-2">Status Sistema</p>
            <div className="flex items-center gap-2.5">
              <div className={`w-2.5 h-2.5 rounded-full ${status === 'running' ? 'bg-info animate-pulse' : 'bg-success'}`} />
              <span className="text-xs font-bold text-slate-800 tracking-wide">
                {status === 'running' ? (statusMessage || 'Varrendo...') : (status === 'done' && statusMessage) || 'Online'}
              </span>
            </div>
          </div>
          {onLogout && (
            <div className="mt-3 flex items-center gap-3 px-1">
              <div className="w-9 h-9 rounded-full bg-accent-light text-accent flex items-center justify-center font-black text-sm uppercase shrink-0">
                {(usuario || '?').slice(0, 1)}
              </div>
              <div className="min-w-0 flex-1">
                <p className="text-sm font-bold text-slate-800 truncate">{usuario}</p>
                <p className="text-[11px] text-slate-400">Conectado</p>
              </div>
              <button
                onClick={onLogout}
                title="Sair"
                aria-label="Sair"
                className="p-2 rounded-lg text-slate-400 hover:text-danger hover:bg-red-50 transition-colors"
              >
                <LogOut className="w-4 h-4" />
              </button>
            </div>
          )}
        </div>
      </aside>

      <div className="flex-1 flex flex-col min-w-0">
        <header className="glass-header flex items-center justify-between">
          <div className="flex items-center gap-6 flex-1">
            <div className="relative w-full max-md group">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400 group-focus-within:text-accent transition-colors" />
              <input
                placeholder="Pesquisar leads ou nichos..."
                value={searchTerm}
                onChange={e => setSearchTerm(e.target.value)}
                className="w-full bg-slate-100/50 border border-slate-200 p-2 pl-10 rounded-lg focus:outline-none focus:border-accent/50 focus:ring-1 focus:ring-accent/20 transition-all text-sm text-slate-800"
              />
            </div>
          </div>

          <div className="flex items-center gap-4">
            <button
              onClick={exportToExcel}
              className="btn-secondary px-4 py-2 text-xs flex items-center gap-2"
              disabled={isExporting || (activeView === 'dashboard' && leads.length === 0)}
            >
              {isExporting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Download className="w-4 h-4" />}
              {isExporting ? "Gerando..." : "Exportar Excel"}
            </button>
            {activeView === 'dashboard' && (
              <button
                onClick={startScrape}
                disabled={status === 'running'}
                className="btn-primary px-5 py-2 text-xs"
              >
                {status === 'running' ? <Loader2 className="w-4 h-4 animate-spin" /> : <Zap className="w-4 h-4" />}
                {status === 'running' ? "Extraindo..." : "Nova Varredura"}
              </button>
            )}
            {taskId !== null && (
              <button onClick={() => cancelTask(taskId)} className="btn-secondary px-4 py-2 text-xs flex items-center gap-2">
                <XCircle className="w-4 h-4" /> Cancelar
              </button>
            )}
            {onLogout && (
              <button onClick={onLogout} title="Sair" aria-label="Sair" className="md:hidden p-2 rounded-lg text-slate-500 hover:text-danger hover:bg-red-50 transition-colors">
                <LogOut className="w-4 h-4" />
              </button>
            )}
            <div className="w-px h-6 bg-slate-200 mx-2" />
            <div className="w-8 h-8 rounded-full bg-slate-100 border border-slate-200 flex items-center justify-center overflow-hidden">
              <User className="w-4 h-4 text-slate-400" />
            </div>
          </div>
        </header>

        <main className="flex-1 p-8 overflow-y-auto custom-scrollbar">
          {activeView === 'tasks' && <TasksView onOpen={openTask} onCancel={cancelTask} onError={setError} />}
          {activeView === 'messages' && (
            <MessagesView templates={templates} nicho={nicho} onChange={t => { setTemplates(t); saveTemplates(t); }} />
          )}
          {(activeView === 'dashboard' || activeView === 'history') && <>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-6 mb-10">
            <div className="stat-card group">
              <div className="flex items-center justify-between mb-4">
                <div className="w-12 h-12 bg-accent/10 text-accent rounded-xl flex items-center justify-center">
                  <Users className="w-6 h-6" />
                </div>
                <div className="text-[10px] font-black text-slate-400 uppercase tracking-widest leading-none">Total Leads</div>
              </div>
              <h3 className="text-3xl font-black text-slate-900 tracking-tight">{leads.length}</h3>
            </div>

            <div className="stat-card group">
              <div className="flex items-center justify-between mb-4">
                <div className="w-12 h-12 bg-info/10 text-info rounded-xl flex items-center justify-center">
                  <Tag className="w-6 h-6" />
                </div>
                <div className="text-[10px] font-black text-slate-400 uppercase tracking-widest leading-none">Nicho Atual</div>
              </div>
              <h3 className="text-xl font-bold text-slate-900 leading-tight truncate">{nicho}</h3>
            </div>

            <div className="stat-card group">
              <div className="flex items-center justify-between mb-4">
                <div className="w-12 h-12 bg-success/10 text-success rounded-xl flex items-center justify-center">
                  <Globe className="w-6 h-6" />
                </div>
                <div className="text-[10px] font-black text-slate-400 uppercase tracking-widest leading-none">Localização</div>
              </div>
              <h3 className="text-xl font-bold text-slate-900 leading-tight truncate" title={locais.map(l => `${l.cidade}-${l.uf}`).join(', ')}>{activeView === 'dashboard' ? (locais.length ? resumoLocais : '—') : cidade}</h3>
            </div>

            <div className="stat-card group">
              <div className="flex items-center justify-between mb-4">
                <div className="w-12 h-12 bg-warning/10 text-warning rounded-xl flex items-center justify-center">
                  <CheckCircle className="w-6 h-6" />
                </div>
                <div className="text-[10px] font-black text-slate-400 uppercase tracking-widest leading-none">Contatados</div>
              </div>
              <h3 className="text-3xl font-black text-slate-900 tracking-tight">{leads.filter(l => l.status === 'Contatado').length}</h3>
            </div>
          </div>

          {activeView === 'dashboard' ? (
            <div className="card-base mb-10 p-4 space-y-4">
              <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.5fr)]">
                <div className="space-y-3">
                  <div className="relative">
                    <Tag className="absolute left-4 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
                    <input
                      placeholder="Nicho (ex: Associação Militar)"
                      value={nicho}
                      onChange={e => setNicho(e.target.value)}
                      className="w-full bg-slate-50/50 hover:bg-slate-50 border border-slate-100 h-14 pl-11 pr-4 rounded-xl text-sm focus:border-accent/40 outline-none transition-all font-semibold text-slate-800"
                    />
                  </div>
                  <div className="flex gap-3">
                    <div className="relative flex-1">
                      <MapPin className="absolute left-4 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400 opacity-50" />
                      <input
                        placeholder={locais.length > 1 ? 'Bairros: só para uma cidade' : 'Bairros (opcionais, separados por vírgula)'}
                        value={locais.length > 1 ? '' : bairros}
                        disabled={bairrosAuto || locais.length > 1}
                        onChange={e => setBairros(e.target.value)}
                        className="w-full bg-slate-50/50 hover:bg-slate-50 border border-slate-100 h-14 pl-11 pr-4 rounded-xl text-sm focus:border-accent/40 outline-none transition-all font-semibold text-slate-800 disabled:opacity-50"
                      />
                    </div>
                    <div className="relative w-36" title="Quantidade de empresas por cidade">
                      <Users className="absolute left-4 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
                      <input
                        type="number"
                        min={1}
                        placeholder="Vol."
                        value={volume}
                        onChange={e => setVolume(Number(e.target.value))}
                        className="w-full bg-slate-50/50 hover:bg-slate-50 border border-slate-100 h-14 pl-11 pr-4 rounded-xl text-sm focus:border-accent/40 outline-none transition-all font-semibold text-slate-800"
                      />
                      <span className="absolute right-3 top-1/2 -translate-y-1/2 text-[10px] font-bold text-slate-400 pointer-events-none">/cidade</span>
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-x-5 gap-y-2 px-1 pt-1">
                    <label className="flex items-center gap-2 cursor-pointer select-none" title="Modo detalhado clica em cada card para buscar mais dados (mais lento)">
                      <input type="checkbox" checked={modoDetalhado} onChange={e => setModoDetalhado(e.target.checked)} className="w-4 h-4 rounded border-slate-300 text-accent focus:ring-accent/30" />
                      <span className="text-xs font-semibold text-slate-500 whitespace-nowrap">Detalhado</span>
                    </label>
                    <label className="flex items-center gap-2 cursor-pointer select-none" title="Percorre os bairros de cada cidade (lista do IBGE), do mais populoso ao menos, até chegar ao volume pedido por cidade. Use para passar do limite de cerca de 50 resultados por busca do Maps.">
                      <input type="checkbox" checked={bairrosAuto} onChange={e => { setBairrosAuto(e.target.checked); if (e.target.checked) setBairros(''); }} className="w-4 h-4 rounded border-slate-300 text-accent focus:ring-accent/30" />
                      <span className="text-xs font-semibold text-slate-500 whitespace-nowrap">Dividir por bairros</span>
                    </label>
                    <label className="flex items-center gap-2 cursor-pointer select-none" title="Não repete cidades que já têm leads deste nicho no banco. Use para continuar uma fila que parou.">
                      <input type="checkbox" checked={pularFeitas} onChange={e => setPularFeitas(e.target.checked)} className="w-4 h-4 rounded border-slate-300 text-accent focus:ring-accent/30" />
                      <span className="text-xs font-semibold text-slate-500 whitespace-nowrap">Pular cidades já feitas</span>
                    </label>
                    {locais.length > 1 && (
                      <label className="flex items-center gap-2 select-none" title="Intervalo entre uma cidade e outra, para o Google não estranhar">
                        <span className="text-xs font-semibold text-slate-500 whitespace-nowrap">Pausa entre cidades</span>
                        <select value={pausa} onChange={e => setPausa(Number(e.target.value))} className="text-xs font-semibold text-slate-700 bg-white border border-slate-200 rounded-lg px-2 py-1 outline-none focus:border-accent/40">
                          <option value={15}>15 s</option>
                          <option value={30}>30 s</option>
                          <option value={60}>1 min</option>
                          <option value={120}>2 min</option>
                          <option value={300}>5 min</option>
                        </select>
                      </label>
                    )}
                  </div>
                </div>
                <CitySelector value={locais} onChange={setLocais} />
              </div>
              <div className="flex flex-wrap gap-2 pt-1 border-t border-slate-100">
              <button
                onClick={startFullFlow}
                disabled={status === 'running'}
                className="!h-14 px-6 rounded-xl font-bold text-sm flex items-center gap-2 transition-all duration-300 bg-gradient-to-r from-violet-500/10 to-accent/10 text-violet-600 border border-violet-200 hover:from-violet-500 hover:to-accent hover:text-white hover:border-violet-500 disabled:opacity-40 disabled:cursor-not-allowed shadow-sm"
              >
                <Zap className="w-5 h-5" />
                <span className="tracking-tight">Fluxo Completo</span>
              </button>
              <button
                onClick={findContacts}
                disabled={leads.length === 0 || status === 'running'}
                className="!h-14 px-6 rounded-xl font-bold text-sm flex items-center gap-2 transition-all duration-300 bg-pink-500/10 text-pink-600 border border-pink-200 hover:bg-pink-500 hover:text-white hover:border-pink-500 disabled:opacity-40 disabled:cursor-not-allowed shadow-sm"
              >
                <Target className="w-5 h-5" />
                <span className="tracking-tight">Buscar Contatos</span>
              </button>
              <button
                onClick={enrichLeads}
                disabled={leads.length === 0 || status === 'running'}
                className="btn-primary !h-14 px-8"
              >
                <Zap className="w-5 h-5 fill-current" />
                <span className="ml-1 tracking-tight">IA ENRIQUECER</span>
              </button>
              </div>
            </div>
          ) : (
            <div className="card-base mb-10 p-2 flex flex-wrap gap-2 items-center bg-blue-50/50 border-blue-100">
              <div className="flex-1 flex gap-2">
                <div className="relative flex-1 min-w-[200px]">
                  <Tag className="absolute left-4 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
                  <input
                    placeholder="Nicho (ex: Clinica Odontologica)"
                    value={nicho}
                    onChange={e => setNicho(e.target.value)}
                    className="w-full bg-white hover:bg-slate-50 border border-slate-200 h-14 pl-11 pr-4 rounded-xl text-sm focus:border-blue-400 outline-none transition-all font-semibold text-slate-800"
                  />
                </div>
                <div className="relative flex-1 min-w-[200px]">
                  <MapPin className="absolute left-4 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
                  <input
                    placeholder="Cidades (separadas por vírgula)"
                    value={cidade}
                    onChange={e => setCidade(e.target.value)}
                    className="w-full bg-white hover:bg-slate-50 border border-slate-200 h-14 pl-11 pr-4 rounded-xl text-sm focus:border-blue-400 outline-none transition-all font-semibold text-slate-800"
                  />
                </div>
                <div className="relative w-24">
                  <Globe className="absolute left-4 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
                  <input
                    placeholder="UF"
                    maxLength={2}
                    value={estado}
                    onChange={e => setEstado(e.target.value.toUpperCase())}
                    className="w-full bg-white hover:bg-slate-50 border border-slate-200 h-14 pl-11 pr-4 rounded-xl text-sm focus:border-blue-400 outline-none transition-all font-semibold text-slate-800 text-center"
                  />
                </div>
              </div>
              <label className="flex items-center gap-2 cursor-pointer select-none px-2" title="Todos os leads com retorno marcado para hoje ou atrasado, de qualquer nicho e cidade">
                <input type="checkbox" checked={onlyReturns} onChange={e => setOnlyReturns(e.target.checked)} className="w-4 h-4 rounded border-slate-300" />
                <span className="text-xs font-semibold text-slate-500 whitespace-nowrap">Só retornos até hoje</span>
              </label>
              <button
                onClick={fetchHistory}
                disabled={status === 'running'}
                className="!h-14 px-8 rounded-xl font-bold text-sm flex items-center gap-2 transition-all duration-300 bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-40 disabled:cursor-not-allowed shadow-md"
              >
                {status === 'running' ? <Loader2 className="w-5 h-5 animate-spin" /> : <Database className="w-5 h-5" />}
                <span className="tracking-tight">Buscar do Banco</span>
              </button>
            </div>
          )}

          <div className="flex flex-wrap items-center justify-end gap-4 mb-3">
            <label className="flex items-center gap-2 text-xs font-semibold text-slate-500">
              Mostrar
              <select value={reason} onChange={e => { setReason(e.target.value); setCurrentPage(1); }} className="border border-slate-200 rounded-lg px-2 py-1 bg-white">
                <option value="">Todos</option>
                {[...new Set([...reasons, ...(reason ? [reason] : [])])].map(r => <option key={r} value={r}>{r}</option>)}
              </select>
            </label>
            <label className="flex items-center gap-2 cursor-pointer select-none">
              <input type="checkbox" checked={sortByScore} onChange={e => setSortByScore(e.target.checked)} className="w-4 h-4 rounded border-slate-300" />
              <span className="text-xs font-semibold text-slate-500">Melhores leads primeiro</span>
            </label>
          </div>

          <div className="card-base !p-0 overflow-hidden">
            <div className="overflow-x-auto">
              <table className="data-table">
                <thead>
                  <tr>
                    <th className="w-10"></th>
                    <th>Pontos</th>
                    <th>Empresa</th>
                    <th>Status</th>
                    <th>WhatsApp / Contato</th>
                    <th>Redes / IA</th>
                    <th>Ações</th>
                  </tr>
                </thead>
                <tbody>
                  <AnimatePresence>
                    {paginatedLeads.map((lead, i) => {
                      const l_nome = (lead.empresa || '').toLowerCase().trim();
                      const l_tel = (lead.telefone || '').replace(/\D/g, '');
                      const leadId = `${l_nome}-${l_tel}-${i}`;
                      const isExpanded = expandedLeadId === leadId;

                      return (
                        <React.Fragment key={leadId}>
                          <motion.tr
                            initial={{ opacity: 0, y: 5 }}
                            animate={{ opacity: 1, y: 0 }}
                            className={`group transition-colors ${isExpanded ? 'bg-slate-50/50' : ''}`}
                          >
                            <td className="w-10 pl-4">
                              <button
                                onClick={() => setExpandedLeadId(isExpanded ? null : leadId)}
                                className="p-1.5 hover:bg-slate-100 rounded-lg transition-colors text-slate-400 hover:text-accent"
                              >
                                {isExpanded ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
                              </button>
                            </td>
                            <td title={lead._motivos?.join(' · ') || 'Ainda sem informações que pontuem'}>
                              <span className={`inline-block min-w-[2.5rem] text-center px-2 py-1 rounded-lg text-xs font-black ${(lead._pontuacao ?? 0) >= 50 ? 'bg-emerald-100 text-emerald-800' : (lead._pontuacao ?? 0) >= 30 ? 'bg-amber-100 text-amber-800' : 'bg-slate-100 text-slate-600'}`}>
                                {lead._pontuacao ?? '-'}
                              </span>
                            </td>
                            <td className="max-w-xs">
                              <div className="font-bold text-slate-900 mb-1 truncate text-base">{lead.empresa}</div>
                              <div className="text-[11px] text-slate-600 flex items-center gap-1.5 font-semibold">
                                <MapPin className="w-3.5 h-3.5 text-accent/60" /> {lead.cidade} {lead.estado && <><span className="text-slate-300 mx-1">-</span> {lead.estado}</>} <span className="text-slate-300 mx-1">|</span> {lead.nicho}
                              </div>
                              {lead.proximo_contato && (
                                <div className={`text-[11px] mt-1 flex items-center gap-1.5 font-semibold ${isLocalDayDue(lead.proximo_contato) ? 'text-red-600' : 'text-slate-500'}`}>
                                  <CalendarClock className="w-3.5 h-3.5" /> Falar de novo em {formatDay(lead.proximo_contato)}
                                </div>
                              )}
                            </td>
                            <td>
                              <select
                                value={lead.status || 'Novo'}
                                onChange={(e) => updateLeadStatus(lead, e.target.value)}
                                className={`badge-status transition-all cursor-pointer focus:outline-none ${lead.status === 'Contatado' ? 'text-emerald-700 border-emerald-200 bg-emerald-50' :
                                  lead.status === 'Agendado' ? 'text-indigo-700 border-indigo-200 bg-indigo-50' :
                                    lead.status === 'Sem Interesse' ? 'text-slate-500 border-slate-200 bg-slate-50' :
                                      lead.status === 'Lixo' ? 'text-red-700 border-red-200 bg-red-50' : 'text-blue-700 border-blue-200 bg-blue-50'
                                  }`}
                              >
                                <option value="Novo">Novo</option>
                                <option value="Contatado">Contatado</option>
                                <option value="Agendado">Agendado</option>
                                <option value="Sem Interesse">Sem Interesse</option>
                                <option value="Lixo">Lixo</option>
                              </select>
                            </td>
                            <td>
                              <div className="flex items-center gap-2">
                                <Zap className="w-4 h-4 text-emerald-500 fill-current opacity-70" />
                                <div className="font-mono text-xs text-slate-900 font-bold">{formatPhone(lead.telefone)}</div>
                              </div>
                              {lead.tipo_tel && <div className="text-[10px] text-slate-400 mt-1 uppercase tracking-widest font-black ml-6">{lead.tipo_tel}</div>}
                            </td>
                            <td>
                              <div className="flex flex-wrap gap-2">
                                {lead.instagram && lead.instagram !== 'Não identificado' && (() => {
                                  // Fix #5: se já é URL completa, não duplicar o domínio
                                  const igUrl = lead.instagram.startsWith('http')
                                    ? lead.instagram
                                    : `https://instagram.com/${lead.instagram.replace('@', '')}`;
                                  return (
                                    <a href={igUrl} target="_blank" rel="noreferrer" className="p-1.5 bg-pink-500/10 text-pink-600 rounded-lg hover:bg-pink-500/20 transition-all">
                                      <Target className="w-3.5 h-3.5" />
                                    </a>
                                  );
                                })()}
                                {hasComplaint(lead) && (
                                  <div className="p-1.5 px-3 bg-red-50 text-red-600 border border-red-100 rounded-lg text-[9px] font-bold flex items-center gap-1.5 shadow-sm">
                                    <AlertCircle className="w-3.5 h-3.5" /> Reclamação Identificada
                                  </div>
                                )}
                                {lead.website === 'Sem site' && (
                                  <div className="p-1.5 px-3 bg-amber-50 text-amber-700 border border-amber-100 rounded-lg text-[9px] font-bold flex items-center gap-1.5 shadow-sm">
                                    <Globe className="w-3.5 h-3.5" /> Sem site
                                  </div>
                                )}
                                {!lead.dores?.length && !known(lead.instagram) && <span className="text-slate-400 text-[10px] italic">Aguardando IA...</span>}
                              </div>
                            </td>
                            <td>
                              <div className="flex gap-2">
                                {phoneDigits(lead.telefone) && <a
                                  href={whatsappLink(lead, templates)}
                                  target="_blank"
                                  rel="noreferrer"
                                  className="p-2 bg-emerald-50 text-emerald-600 border border-emerald-100 rounded-lg hover:bg-emerald-600 hover:text-white transition-all duration-300 shadow-sm"
                                  title="Enviar WhatsApp"
                                >
                                  <Zap className="w-4 h-4 fill-current" />
                                </a>}
                                <button
                                  onClick={() => researchLead(lead)}
                                  className="p-2 bg-slate-50 text-slate-400 border border-slate-200 rounded-lg hover:text-accent hover:border-accent/40 transition-all duration-300 shadow-sm"
                                  title="Pesquisar no Google"
                                >
                                  <Search className="w-4 h-4" />
                                </button>
                              </div>
                            </td>
                          </motion.tr>

                          {isExpanded && (
                            <motion.tr
                              initial={{ opacity: 0, height: 0 }}
                              animate={{ opacity: 1, height: 'auto' }}
                              exit={{ opacity: 0, height: 0 }}
                              className="bg-slate-50/50"
                            >
                              <td colSpan={7} className="p-0 border-none">
                                <div className="px-14 py-6 grid grid-cols-1 md:grid-cols-3 gap-8 text-sm">
                                  {/* Coluna 1: Decisor e Contexto */}
                                  <div>
                                    <h4 className="text-[10px] font-black uppercase tracking-widest text-slate-400 mb-3 flex items-center gap-2">
                                      <User className="w-3.5 h-3.5" /> Decisor Principal
                                    </h4>
                                    <div className="bg-white p-3 rounded-xl border border-slate-100 shadow-sm">
                                      <p className="font-bold text-slate-900">{known(lead.decisor) || "Nome não identificado"}</p>
                                      {lead.cnpj && (
                                        <p className="text-[11px] text-slate-500 mt-1">
                                          {lead.razao_social}<br />CNPJ {formatCnpj(lead.cnpj)}
                                          {lead.data_abertura && <><br />Aberta em {formatDay(lead.data_abertura)}</>}
                                        </p>
                                      )}
                                    </div>
                                    <div className="mt-4">
                                      <h4 className="text-[10px] font-black uppercase tracking-widest text-slate-400 mb-2">Google Meu Negócio</h4>
                                      <div className="flex flex-col gap-1">
                                        <p className="text-xs text-slate-600 font-semibold flex items-center gap-1">
                                          <span className="text-yellow-500 text-sm">★</span> {lead.nota_google && lead.nota_google !== "Não identificado" ? lead.nota_google : "-"}
                                          {known(lead.avaliacoes_google) && <span className="text-slate-400 font-normal">({lead.avaliacoes_google} avaliações)</span>}
                                        </p>
                                        {lead.perfil_sem_dono && <p className="text-[11px] text-amber-700 font-semibold">Perfil sem dono no Google</p>}
                                        {lead._motivos?.includes('Pode ser nova') && <p className="text-[11px] text-emerald-700 font-semibold">Pode ser uma empresa nova</p>}
                                        {/^Fechada/.test(lead.situacao_google || '') && <p className="text-[11px] text-red-600 font-semibold">{lead.situacao_google}</p>}
                                        <p className="text-[11px] text-slate-500 truncate">{lead.categoria_google && lead.categoria_google !== "Não identificado" ? lead.categoria_google : "Categoria genérica"}</p>
                                      </div>
                                    </div>
                                    <div className="mt-4 flex flex-col gap-3">
                                      <div>
                                        <h4 className="text-[10px] font-black uppercase tracking-widest text-slate-400 mb-1">Website</h4>
                                        {lead.website?.startsWith('http')
                                          ? <a href={lead.website} target="_blank" rel="noreferrer" className="text-accent font-semibold hover:underline truncate block max-w-xs">{lead.website}</a>
                                          : <p className="text-xs text-slate-400 italic">{lead.website || 'Não identificado'}</p>}
                                        {lead.diagnostico_site && (
                                          <ul className={`mt-1 text-[11px] ${lead._motivos?.includes('Site com problema') ? 'text-amber-700 font-semibold' : 'text-slate-500'}`}>
                                            {lead.diagnostico_site.split('; ').map(item => <li key={item}>{item}</li>)}
                                          </ul>
                                        )}
                                      </div>
                                      <div>
                                        <h4 className="text-[10px] font-black uppercase tracking-widest text-slate-400 mb-1">Endereço</h4>
                                        <p className="text-xs text-slate-600">{known(lead.endereco) || 'Não identificado'}</p>
                                        {lead.maps_url?.startsWith('https://') && <a href={lead.maps_url} target="_blank" rel="noreferrer" className="text-xs text-accent font-semibold hover:underline">Abrir no Google Maps</a>}
                                      </div>
                                      <div>
                                        <h4 className="text-[10px] font-black uppercase tracking-widest text-slate-400 mb-1">E-mail Comercial</h4>
                                        {lead.email && lead.email !== 'Não identificado' ? (
                                          <a href={`mailto:${lead.email}`} className="text-slate-900 font-bold hover:text-accent transition-colors flex items-center gap-2">
                                            <Download className="w-3.5 h-3.5 rotate-[-90deg]" /> {lead.email}
                                          </a>
                                        ) : (
                                          <p className="text-xs text-slate-400 italic">Email não identificado</p>
                                        )}
                                      </div>
                                    </div>
                                  </div>

                                  {/* Coluna 2: Dores / Pain Points */}
                                  <div>
                                    <h4 className="text-[10px] font-black uppercase tracking-widest text-slate-400 mb-3 flex items-center gap-2">
                                      <Activity className="w-3.5 h-3.5" /> Dores Identificadas (IA)
                                    </h4>
                                    <div className="space-y-2">
                                      {lead.dores && lead.dores.length > 0 ? lead.dores.map((dor, index) => (
                                        <div key={index} className="flex gap-2 items-start text-xs font-semibold text-slate-700 bg-white/50 p-2 rounded-lg border border-slate-100">
                                          <div className="w-4 h-4 rounded-full bg-accent/10 text-accent flex items-center justify-center shrink-0 mt-0.5">•</div>
                                          {dor}
                                        </div>
                                      )) : <p className="text-xs text-slate-400 italic">Nenhuma dor identificada ainda.</p>}
                                    </div>
                                  </div>

                                  {/* Coluna 3: Reclamação / Feedback */}
                                  <div>
                                    <h4 className="text-[10px] font-black uppercase tracking-widest text-slate-400 mb-3 flex items-center gap-2">
                                      <AlertCircle className="w-3.5 h-3.5" /> Sentimento dos Clientes
                                    </h4>
                                    <div className={`p-4 rounded-xl border ${hasComplaint(lead) ? 'bg-red-50/50 border-red-100 text-red-900' : 'bg-slate-50 border-slate-200 text-slate-700'}`}>
                                      <p className="text-xs leading-relaxed">
                                        {hasComplaint(lead) ? lead.reclamacao
                                          : lead.reviews?.length ? 'Nenhuma reclamação clara nas avaliações lidas.'
                                            : 'Avaliações não lidas.'}
                                      </p>
                                    </div>
                                    {lead.reviews && lead.reviews.length > 0 && (
                                      <div className="mt-3">
                                        <p className="text-[10px] font-bold text-slate-400 uppercase mb-1">Amostra de avaliação:</p>
                                        <p className="text-[11px] text-slate-500 italic line-clamp-3">"{lead.reviews[0]}"</p>
                                      </div>
                                    )}
                                  </div>
                                  <ContactPanel lead={lead} onSaved={changes => changeLead(lead, changes)} onError={setError} />
                                </div>
                              </td>
                            </motion.tr>
                          )}
                        </React.Fragment>
                      );
                    })}
                  </AnimatePresence>
                </tbody>
              </table>
            </div>

            <div className="p-4 border-t border-slate-100 flex items-center justify-between">
              <div className="text-xs text-slate-500 font-medium">
                Mostrando <span className="text-slate-900 font-bold">{(currentPage - 1) * ITEMS_PER_PAGE + 1}</span> a <span className="text-slate-900 font-bold">{Math.min(currentPage * ITEMS_PER_PAGE, filteredLeads.length)}</span> de <span className="text-slate-900 font-bold">{filteredLeads.length}</span> leads
              </div>
              <div className="flex gap-2">
                <button
                  onClick={() => setCurrentPage(p => Math.max(1, p - 1))}
                  disabled={currentPage === 1}
                  className="p-2 bg-white border border-slate-200 rounded-lg shadow-sm disabled:opacity-30 disabled:cursor-not-allowed hover:bg-slate-50 transition-colors"
                >
                  <ChevronLeft className="w-4 h-4" />
                </button>
                <div className="px-3 flex items-center bg-white border border-slate-200 rounded-lg text-xs font-bold text-slate-700 shadow-sm">
                  {currentPage} / {totalPages}
                </div>
                <button
                  onClick={() => setCurrentPage(p => Math.min(totalPages, p + 1))}
                  disabled={currentPage === totalPages}
                  className="p-2 bg-white border border-slate-200 rounded-lg shadow-sm disabled:opacity-30 disabled:cursor-not-allowed hover:bg-slate-50 transition-colors"
                >
                  <ChevronRight className="w-4 h-4" />
                </button>
              </div>
            </div>
          </div>

          {status === 'idle' && leads.length === 0 && activeView === 'dashboard' && (
            <div className="mt-12 text-center py-20 bg-white border border-slate-200 rounded-3xl shadow-sm">
              <div className="w-16 h-16 bg-slate-50 text-slate-300 rounded-full flex items-center justify-center mx-auto mb-6">
                <Search className="w-8 h-8" />
              </div>
              <h3 className="text-xl font-bold text-slate-800">Nenhum dado extraído ainda</h3>
              <p className="text-sm text-slate-500 max-w-xs mx-auto mt-2 leading-relaxed">Configure o nicho e localização acima e inicie uma varredura para começar a capturar leads qualificados.</p>
            </div>
          )}

          {status === 'idle' && leads.length === 0 && activeView === 'history' && (
            <div className="mt-12 text-center py-20 bg-white border border-slate-200 rounded-3xl shadow-sm">
              <div className="w-16 h-16 bg-blue-50 text-blue-300 rounded-full flex items-center justify-center mx-auto mb-6">
                <Database className="w-8 h-8" />
              </div>
              <h3 className="text-xl font-bold text-slate-800">Consulte seu Banco de Dados</h3>
              <p className="text-sm text-slate-500 max-w-xs mx-auto mt-2 leading-relaxed">Defina os filtros (Nicho, Cidade, UF) e clique em "Buscar do Banco" para carregar os leads já salvos.</p>
            </div>
          )}

          {status === 'running' && leads.length === 0 && (
            <div className="mt-12 text-center py-20">
              <div className="w-20 h-20 border-4 border-accent/20 border-t-accent rounded-full animate-spin mx-auto mb-8"></div>
              <h3 className="text-xl font-bold text-accent animate-pulse tracking-tight">{statusMessage || "Varredura em Andamento..."}</h3>
              {/* Fix #18: progress já é percentual 0-100, totalSteps nunca era setado */}
              {progress > 0 && (
                <div className="mt-6 max-w-sm mx-auto">
                  <div className="flex justify-between text-[11px] mb-3 font-black uppercase text-slate-500 tracking-wider">
                    <span>Progresso Total</span>
                    <span>{progress}%</span>
                  </div>
                  <div className="h-2.5 w-full bg-slate-100 rounded-full overflow-hidden border border-slate-200 shadow-inner">
                    <motion.div
                      className="h-full bg-accent"
                      initial={{ width: 0 }}
                      animate={{ width: `${progress}%` }}
                    />
                  </div>
                </div>
              )}
            </div>
          )}

          </>}

          {error && (
            <div className="fixed bottom-8 right-8 bg-danger border border-white/20 p-4 rounded-xl shadow-2xl z-50 flex gap-3 items-center animate-in fade-in slide-in-from-bottom-5">
              <AlertCircle className="w-5 h-5" />
              <p className="text-sm font-bold">{error}</p>
              <button onClick={() => setError(null)} className="ml-4 hover:opacity-70">✕</button>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
