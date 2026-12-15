import React, { useState, useEffect } from 'react';
import { Search, MapPin, Download, AlertCircle, Loader2, Target, Zap, Activity, User, ChevronLeft, ChevronRight, ChevronDown, ChevronUp, Users, Tag, Globe, CheckCircle, Database } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import axios from 'axios';

// Fix #12: usar variável de ambiente do Vite para permitir deploy em produção
const API_BASE = (import.meta as any).env?.VITE_API_BASE ?? "http://localhost:5000/api";

// Helper: detecta se o texto de reclamação é na verdade positivo
const isPositiveFeedback = (text?: string): boolean => {
  if (!text) return false;
  const lower = text.toLowerCase();
  const positiveKeywords = ['sem reclamações', 'sem reclamação', 'ótima reputação', 'boa reputação',
    'excelente', 'bom atendimento', 'ótimo atendimento', 'bem avaliado', 'clientes satisfeitos',
    'não identificado', 'sem reclamações recorrentes'];
  return positiveKeywords.some(kw => lower.includes(kw));
};

interface Lead {
  empresa: string;
  telefone: string;
  cidade: string;
  estado?: string;
  nicho: string;
  website?: string;
  instagram?: string;
  tipo_tel?: string;
  dores?: string[];
  decisor?: string;
  status?: 'Novo' | 'Contatado' | 'Agendado' | 'Sem Interesse' | 'Lixo';
  email?: string;
  reviews?: string[];
  reclamacao?: string;
  nota_google?: string;
  avaliacoes_google?: string;
  categoria_google?: string;
  _telefone_anterior?: string; // vem da busca de Instagram, que pode trocar o telefone
}

// Só os dígitos, sem o DDI 55 (que também é DDD: por isso a checagem de tamanho)
const phoneDigits = (phone?: string | null): string => {
  const digits = (phone || '').replace(/\D/g, '');
  return digits.startsWith('55') && digits.length >= 12 ? digits.slice(2) : digits;
};

const formatPhone = (phone?: string): string => {
  const d = phoneDigits(phone);
  if ((d.length !== 10 && d.length !== 11) || d.startsWith('0')) return phone || '';
  return `(${d.slice(0, 2)}) ${d.slice(2, -4)}-${d.slice(-4)}`;
};

const isSameLead = (original: Lead, updated: Lead): boolean => {
  const name = (l: Lead) => (l.empresa || '').toLowerCase().trim();
  if (name(original) !== name(updated)) return false;
  const updatedPhone = '_telefone_anterior' in updated ? updated._telefone_anterior : updated.telefone;
  return phoneDigits(original.telefone) === phoneDigits(updatedPhone);
};

export default function App() {
  const [nicho, setNicho] = useState('Clinica Odontologica');
  const [cidade, setCidade] = useState('Fortaleza');
  const [bairros, setBairros] = useState('');
  const [estado, setEstado] = useState('CE');
  const [volume, setVolume] = useState(50);
  const [delay] = useState(4.0);
  const [modoDetalhado, setModoDetalhado] = useState(false);
  const [status, setStatus] = useState<'idle' | 'running' | 'done' | 'error' | 'enriching'>('idle');
  const [leads, setLeads] = useState<Lead[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [waMessage] = useState('Olá! Vi sua empresa [Empresa] no Google e gostaria de conversar.');
  const [, setIsEnriching] = useState(false);
  const [progress, setProgress] = useState(0);
  const [, setTotalSteps] = useState(0);
  const [statusMessage, setStatusMessage] = useState('');
  const [currentPage, setCurrentPage] = useState(1);
  const [searchTerm, setSearchTerm] = useState('');
  const [expandedLeadId, setExpandedLeadId] = useState<string | null>(null);
  const [activeView, setActiveView] = useState<'dashboard' | 'history'>('dashboard');
  const [isExporting, setIsExporting] = useState(false);
  const ITEMS_PER_PAGE = 50;

  useEffect(() => {
    let interval: ReturnType<typeof setInterval>; // Fix #13: tipo correto
    if (status === 'running') {
      interval = setInterval(async () => {
        try {
          const res = await axios.get(`${API_BASE}/status`);
          if (res.data.error) {
            setError(res.data.error);
            setStatus('error');
          } else if (!res.data.running && res.data.status === 'completed') {
            const newResults: Lead[] = res.data.last_results || [];

            setLeads(prev => {
              // Só enriquecimento e Instagram devolvem parte da lista; o resto substitui tudo
              const isPartial = res.data.type === 'enrich' || res.data.type === 'instagram';
              if (prev.length === 0 || !isPartial) {
                return newResults;
              }
              return prev.map(original => {
                const enriched = newResults.find(e => isSameLead(original, e));
                return enriched ? { ...original, ...enriched, status: original.status } : original;
              });
            });

            setStatusMessage(res.data.status_message || '');
            setStatus('done');
            setProgress(0);
            setTotalSteps(0);
            clearInterval(interval);
          } else {
            setProgress(res.data.progress || 0);
            setStatusMessage(res.data.status_message || '');
          }
        } catch (e) {
          console.error("Erro no polling", e);
        }
      }, 3000);
    }
    return () => clearInterval(interval);
  }, [status]);

  const startScrape = async () => {
    try {
      setError(null);
      setLeads([]);
      setStatus('running');
      setProgress(0);
      setTotalSteps(0);
      setStatusMessage('Iniciando...');
      setCurrentPage(1);
      await axios.post(`${API_BASE}/scrape`, { nicho, cidade, estado, bairros, volume, delay, modo_rapido: !modoDetalhado });
    } catch (e: any) {
      setError(e.response?.data?.error || "Erro ao conectar com o servidor.");
      setStatus('error');
    }
  };

  const startFullFlow = async () => {
    try {
      setError(null);
      setLeads([]);
      setStatus('running');
      setProgress(0);
      setStatusMessage('[1/3] Iniciando varredura...');
      setCurrentPage(1);
      await axios.post(`${API_BASE}/fullflow`, { nicho, cidade, estado, bairros, volume, delay, modo_rapido: !modoDetalhado });
    } catch (e: any) {
      setError(e.response?.data?.error || "Erro ao conectar com o servidor.");
      setStatus('error');
    }
  };

  const enrichLeads = async () => {
    const leadsToEnrich = leads.filter(l => !l.tipo_tel || !l.dores || (l.dores && l.dores.length === 0) || !l.decisor);

    if (leadsToEnrich.length === 0) {
      setError("Todos os leads atuais já possuem dados de enriquecimento.");
      return;
    }

    try {
      setStatus('enriching');
      setIsEnriching(true);
      setError(null);
      await axios.post(`${API_BASE}/enrich`, { leads: leadsToEnrich });
      setStatusMessage("Enriquecimento iniciado na fila...");
      setStatus('running');

    } catch (e: any) {
      setError(e.response?.data?.error || "Erro ao disparar enriquecimento.");
      setStatus('error');
    } finally {
      setIsEnriching(false);
    }
  };

  const discoverInstagram = async () => {
    const leadsToSearch = leads.filter(l =>
      (!l.instagram || l.instagram === 'Não identificado') &&
      l.website && l.website !== 'Não identificado'
    );

    if (leadsToSearch.length === 0) {
      setError("Nenhum lead elegível para busca de Instagram (todos já possuem ou não têm website).");
      return;
    }

    try {
      setStatus('running');
      setError(null);
      await axios.post(`${API_BASE}/instagram`, { leads: leadsToSearch });
      setStatusMessage(`Buscando Instagram em ${leadsToSearch.length} leads...`);
    } catch (e: any) {
      setError(e.response?.data?.error || "Erro ao disparar busca de Instagram.");
      setStatus('error');
    }
  };

  const fetchHistory = async () => {
    try {
      setStatus('running');
      setError(null);
      const res = await axios.get(`${API_BASE}/leads`, {
        params: { nicho, cidade, estado }
      });
      setLeads(res.data);
      setStatusMessage('');
      setCurrentPage(1);
      setStatus('done');
    } catch (e: any) {
      setError(e.response?.data?.error || "Erro ao buscar histórico no banco.");
      setStatus('error');
    }
  };

  const updateLeadStatus = async (lead: Lead, newStatus: string) => {
    try {
      await axios.post(`${API_BASE}/leads/status`, {
        empresa: lead.empresa,
        telefone: lead.telefone,
        status: newStatus
      });
      setLeads(prev => prev.map(l => {
        const match = l.empresa === lead.empresa && l.telefone === lead.telefone;
        return match ? { ...l, status: newStatus as any } : l;
      }));
    } catch (e: any) {
      setError("Erro ao atualizar status no banco.");
    }
  };

  const getWaLink = (lead: Lead) => {
    const tel = lead.telefone || '';
    const cleanNum = tel.replace(/\D/g, '');
    const formattedNum = cleanNum.length <= 11 ? `55${cleanNum}` : cleanNum;
    const msg = waMessage.replace('[Empresa]', lead.empresa || 'Empresa');
    return `https://wa.me/${formattedNum}?text=${encodeURIComponent(msg)}`;
  };

  const researchLead = (lead: Lead) => {
    const query = encodeURIComponent(`${lead.empresa || ''} ${lead.cidade || ''}`);
    window.open(`https://www.google.com/search?q=${query}`, '_blank');
  };

  const filteredLeads = leads.filter(lead => {
    const term = searchTerm.toLowerCase().trim();
    if (!term) return true;

    const e_nome = (lead.empresa || '').toLowerCase();
    const e_cidade = (lead.cidade || '').toLowerCase();
    const e_nicho = (lead.nicho || '').toLowerCase();

    return e_nome.includes(term) || e_cidade.includes(term) || e_nicho.includes(term);
  });

  const totalPages = Math.ceil(filteredLeads.length / ITEMS_PER_PAGE) || 1;
  const paginatedLeads = filteredLeads.slice((currentPage - 1) * ITEMS_PER_PAGE, currentPage * ITEMS_PER_PAGE);

  const exportToCSV = async () => {
    // Se estiver no dashboard só com extrações temporárias, usa o leads do state
    if (activeView === 'dashboard') {
      if (leads.length === 0) return;
      downloadCSV(leads);
      return;
    }

    // Se estiver no history de busca, faz fetch do banco todo para o nicho/cidade
    try {
      setIsExporting(true);
      const res = await axios.get(`${API_BASE}/export`, {
        params: { nicho, cidade, estado }
      });
      if (res.data && res.data.length > 0) {
        downloadCSV(res.data);
      } else {
        setError("Nenhum dado encontrado para exportação no banco de dados.");
      }
    } catch (e: any) {
      setError("Erro ao tentar buscar base completa para exportação.");
    } finally {
      setIsExporting(false);
    }
  };

  const downloadCSV = (dataToExport: Lead[]) => {
    const headers = ["Empresa", "Telefone", "Tipo", "Cidade", "Estado", "Nicho", "Website", "Instagram", "Decisor", "Email", "Dores", "Reclamacao", "Status"];
    const csvContent = [
      headers.join(","),
      ...dataToExport.map(lead => [
        `"${(lead.empresa || '').replace(/"/g, '""')}"`,
        `"${lead.telefone || ''}"`,
        `"${lead.tipo_tel || ''}"`,
        `"${lead.cidade || ''}"`,
        `"${lead.estado || ''}"`,
        `"${lead.nicho || ''}"`,
        `"${lead.website || ''}"`,
        `"${lead.instagram || ''}"`,
        `"${lead.decisor || ''}"`,
        `"${lead.email || ''}"`,
        `"${(lead.dores || []).join('; ')}"`,
        `"${(lead.reclamacao || '').replace(/"/g, '""')}"`,
        `"${lead.status || 'Novo'}"`
      ].join(","))
    ].join("\n");
    const blob = new Blob([`\uFEFF${csvContent}`], { type: 'text/csv;charset=utf-8;' });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.setAttribute("download", `leads_${nicho.replace(/\s+/g, '_') || 'export'}.csv`);
    link.click();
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
          <div className="sidebar-link">
            <User className="w-5 h-5" />
            <span>Clientes</span>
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
              onClick={exportToCSV}
              className="btn-secondary px-4 py-2 text-xs flex items-center gap-2"
              disabled={activeView === 'dashboard' ? leads.length === 0 : isExporting}
            >
              {isExporting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Download className="w-4 h-4" />}
              {isExporting ? "Gerando..." : "Exportar"}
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
            <div className="w-px h-6 bg-slate-200 mx-2" />
            <div className="w-8 h-8 rounded-full bg-slate-100 border border-slate-200 flex items-center justify-center overflow-hidden">
              <User className="w-4 h-4 text-slate-400" />
            </div>
          </div>
        </header>

        <main className="flex-1 p-8 overflow-y-auto custom-scrollbar">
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
              <h3 className="text-xl font-bold text-slate-900 leading-tight truncate">{cidade}</h3>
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
            <div className="card-base mb-10 p-2 flex flex-wrap gap-2 items-center">
              <div className="flex-1 flex gap-2">
                <div className="relative flex-1 min-w-[200px]">
                  <Tag className="absolute left-4 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
                  <input
                    placeholder="Nicho (ex: Clinica Odontologica)"
                    value={nicho}
                    onChange={e => setNicho(e.target.value)}
                    className="w-full bg-slate-50/50 hover:bg-slate-50 border border-slate-100 h-14 pl-11 pr-4 rounded-xl text-sm focus:border-accent/40 outline-none transition-all font-semibold text-slate-800"
                  />
                </div>
                <div className="relative flex-1 min-w-[200px]">
                  <MapPin className="absolute left-4 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
                  <input
                    placeholder="Cidades (separadas por vírgula)"
                    value={cidade}
                    onChange={e => setCidade(e.target.value)}
                    className="w-full bg-slate-50/50 hover:bg-slate-50 border border-slate-100 h-14 pl-11 pr-4 rounded-xl text-sm focus:border-accent/40 outline-none transition-all font-semibold text-slate-800"
                  />
                </div>
                <div className="relative flex-1 min-w-[200px]">
                  <MapPin className="absolute left-4 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400 opacity-50" />
                  <input
                    placeholder="Bairros (Opcionais, separados por vírgula)"
                    value={bairros}
                    onChange={e => setBairros(e.target.value)}
                    className="w-full bg-slate-50/50 hover:bg-slate-50 border border-slate-100 h-14 pl-11 pr-4 rounded-xl text-sm focus:border-accent/40 outline-none transition-all font-semibold text-slate-800"
                  />
                </div>
                <div className="relative w-24">
                  <Globe className="absolute left-4 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
                  <input
                    placeholder="UF"
                    maxLength={2}
                    value={estado}
                    onChange={e => setEstado(e.target.value.toUpperCase())}
                    className="w-full bg-slate-50/50 hover:bg-slate-50 border border-slate-100 h-14 pl-11 pr-4 rounded-xl text-sm focus:border-accent/40 outline-none transition-all font-semibold text-slate-800 text-center"
                  />
                </div>
                <div className="relative w-32">
                  <Users className="absolute left-4 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
                  <input
                    type="number"
                    placeholder="Vol."
                    value={volume}
                    onChange={e => setVolume(Number(e.target.value))}
                    className="w-full bg-slate-50/50 hover:bg-slate-50 border border-slate-100 h-14 pl-11 pr-4 rounded-xl text-sm focus:border-accent/40 outline-none transition-all font-semibold text-slate-800"
                  />
                </div>
              </div>
              <label className="flex items-center gap-2 cursor-pointer select-none" title="Modo detalhado clica em cada card para buscar mais dados (mais lento)">
                <input
                  type="checkbox"
                  checked={modoDetalhado}
                  onChange={e => setModoDetalhado(e.target.checked)}
                  className="w-4 h-4 rounded border-slate-300 text-accent focus:ring-accent/30"
                />
                <span className="text-xs font-semibold text-slate-500 whitespace-nowrap">Detalhado</span>
              </label>
              <button
                onClick={startFullFlow}
                disabled={status === 'running' || status === 'enriching'}
                className="!h-14 px-6 rounded-xl font-bold text-sm flex items-center gap-2 transition-all duration-300 bg-gradient-to-r from-violet-500/10 to-accent/10 text-violet-600 border border-violet-200 hover:from-violet-500 hover:to-accent hover:text-white hover:border-violet-500 disabled:opacity-40 disabled:cursor-not-allowed shadow-sm"
              >
                <Zap className="w-5 h-5" />
                <span className="tracking-tight">Fluxo Completo</span>
              </button>
              <button
                onClick={discoverInstagram}
                disabled={leads.length === 0 || status === 'running'}
                className="!h-14 px-6 rounded-xl font-bold text-sm flex items-center gap-2 transition-all duration-300 bg-pink-500/10 text-pink-600 border border-pink-200 hover:bg-pink-500 hover:text-white hover:border-pink-500 disabled:opacity-40 disabled:cursor-not-allowed shadow-sm"
              >
                <Target className="w-5 h-5" />
                <span className="tracking-tight">Buscar IG</span>
              </button>
              <button
                onClick={enrichLeads}
                disabled={leads.length === 0 || status === 'enriching'}
                className="btn-primary !h-14 px-8"
              >
                {status === 'enriching' ? <Loader2 className="w-5 h-5 animate-spin" /> : <Zap className="w-5 h-5 fill-current" />}
                <span className="ml-1 tracking-tight">IA ENRIQUECER</span>
              </button>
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

          <div className="card-base !p-0 overflow-hidden">
            <div className="overflow-x-auto">
              <table className="data-table">
                <thead>
                  <tr>
                    <th className="w-10"></th>
                    <th>Empresa</th>
                    <th>Status</th>
                    <th>WhatsApp / Contato</th>
                    <th>Redes / IA</th>
                    <th>Ações</th>
                  </tr>
                </thead>
                <tbody>
                  <AnimatePresence mode='popLayout'>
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
                            <td className="max-w-xs">
                              <div className="font-bold text-slate-900 mb-1 truncate text-base">{lead.empresa}</div>
                              <div className="text-[11px] text-slate-600 flex items-center gap-1.5 font-semibold">
                                <MapPin className="w-3.5 h-3.5 text-accent/60" /> {lead.cidade} {lead.estado && <><span className="text-slate-300 mx-1">-</span> {lead.estado}</>} <span className="text-slate-300 mx-1">|</span> {lead.nicho}
                              </div>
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
                                {lead.reclamacao && !isPositiveFeedback(lead.reclamacao) ? (
                                  <div className="p-1.5 px-3 bg-red-50 text-red-600 border border-red-100 rounded-lg text-[9px] font-bold flex items-center gap-1.5 shadow-sm">
                                    <AlertCircle className="w-3.5 h-3.5" /> Reclamação Identificada
                                  </div>
                                ) : lead.reclamacao && isPositiveFeedback(lead.reclamacao) ? (
                                  <div className="p-1.5 px-3 bg-emerald-50 text-emerald-600 border border-emerald-100 rounded-lg text-[9px] font-bold flex items-center gap-1.5 shadow-sm">
                                    <CheckCircle className="w-3.5 h-3.5" /> Sem Reclamações
                                  </div>
                                ) : null}
                                {!lead.reclamacao && !lead.instagram && <span className="text-slate-400 text-[10px] italic">Aguardando IA...</span>}
                              </div>
                            </td>
                            <td>
                              <div className="flex gap-2">
                                <a
                                  href={getWaLink(lead)}
                                  target="_blank"
                                  rel="noreferrer"
                                  className="p-2 bg-emerald-50 text-emerald-600 border border-emerald-100 rounded-lg hover:bg-emerald-600 hover:text-white transition-all duration-300 shadow-sm"
                                  title="Enviar WhatsApp"
                                >
                                  <Zap className="w-4 h-4 fill-current" />
                                </a>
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
                              <td colSpan={6} className="p-0 border-none">
                                <div className="px-14 py-6 grid grid-cols-1 md:grid-cols-3 gap-8 text-sm">
                                  {/* Coluna 1: Decisor e Contexto */}
                                  <div>
                                    <h4 className="text-[10px] font-black uppercase tracking-widest text-slate-400 mb-3 flex items-center gap-2">
                                      <User className="w-3.5 h-3.5" /> Decisor Principal
                                    </h4>
                                    <div className="bg-white p-3 rounded-xl border border-slate-100 shadow-sm">
                                      <p className="font-bold text-slate-900">{lead.decisor || "Nome não identificado"}</p>
                                      <p className="text-[11px] text-slate-500 mt-1 italic">Proprietário / Gerente</p>
                                    </div>
                                    <div className="mt-4">
                                      <h4 className="text-[10px] font-black uppercase tracking-widest text-slate-400 mb-2">Google Meu Negócio</h4>
                                      <div className="flex flex-col gap-1">
                                        <p className="text-xs text-slate-600 font-semibold flex items-center gap-1">
                                          <span className="text-yellow-500 text-sm">★</span> {lead.nota_google && lead.nota_google !== "Não identificado" ? lead.nota_google : "-"}
                                          <span className="text-slate-400 font-normal">({lead.avaliacoes_google && lead.avaliacoes_google !== "Não identificado" ? lead.avaliacoes_google : "0"} reviews)</span>
                                        </p>
                                        <p className="text-[11px] text-slate-500 truncate">{lead.categoria_google && lead.categoria_google !== "Não identificado" ? lead.categoria_google : "Categoria genérica"}</p>
                                      </div>
                                    </div>
                                    <div className="mt-4 flex flex-col gap-3">
                                      <div>
                                        <h4 className="text-[10px] font-black uppercase tracking-widest text-slate-400 mb-1">Website</h4>
                                        <a href={lead.website} target="_blank" rel="noreferrer" className="text-accent font-semibold hover:underline truncate block max-w-xs">{lead.website || 'N/A'}</a>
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
                                    <div className={`p-4 rounded-xl border ${lead.reclamacao && !isPositiveFeedback(lead.reclamacao) ? 'bg-red-50/50 border-red-100 text-red-900' : 'bg-success/5 border-success/10 text-emerald-900'}`}>
                                      <p className="font-bold mb-1">Status de Feedback (Resumo IA):</p>
                                      <p className="text-xs leading-relaxed">{lead.reclamacao || "IA analisando comentários..."}</p>
                                    </div>
                                    {/* Exibir apenas se houver uma review real longa o suficiente, não o própio nome da empresa */}
                                    {(() => {
                                      if (!lead.reviews || lead.reviews.length === 0) return null;

                                      // Procura a primeira string no array que parece ser um comentário real (mais de 15 caracteres)
                                      // Ignorando strings curtas que podem ser apenas o título da listagem (ex: "Clínica X")
                                      const realReview = lead.reviews.find(r => r.length > 20 && !r.includes("55") && !r.includes("Não identificado"));

                                      if (!realReview) return null;

                                      return (
                                        <div className="mt-3">
                                          <p className="text-[10px] font-bold text-slate-400 uppercase mb-1">Amostra de Comentário Prático:</p>
                                          <p className="text-[11px] text-slate-500 italic line-clamp-3">"{realReview}"</p>
                                        </div>
                                      );
                                    })()}
                                  </div>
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
