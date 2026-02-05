import { useState, useEffect } from 'react';
import { Search, MapPin, Download, AlertCircle, Loader2, Target, Zap, Activity } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import axios from 'axios';

const API_BASE = "http://localhost:5000/api";

interface Lead {
  Empresa: string;
  Telefone: string;
  Cidade: string;
  Nicho: string;
  Info: string;
  tipo_tel?: string;
  dores?: string[];
  decisor?: string;
}

const HudSection = ({ title, children }: { title: string, children: React.ReactNode }) => (
  <div className="relative tech-border bg-surface/20 p-4 pt-6">
    <div className="hud-tl" /><div className="hud-tr" /><div className="hud-bl" /><div className="hud-br" />
    <span className="absolute -top-2 left-3 bg-background px-2 text-[9px] uppercase tracking-[0.3em] text-accent font-bold">
      {title}
    </span>
    {children}
  </div>
);

export default function App() {
  const [nicho, setNicho] = useState('Clinica Odontologica');
  const [cidade, setCidade] = useState('Fortaleza');
  const [estado, setEstado] = useState('CE');
  const [volume, setVolume] = useState(50);
  const [delay, setDelay] = useState(4.0);
  const [status, setStatus] = useState<'idle' | 'running' | 'done' | 'error'>('idle');
  const [leads, setLeads] = useState<Lead[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [waMessage, setWaMessage] = useState('Olá! Vi sua empresa [Empresa] no Google e gostaria de conversar.');
  const [isEnriching, setIsEnriching] = useState(false);

  useEffect(() => {
    let interval: any;
    if (status === 'running') {
      interval = setInterval(async () => {
        try {
          const res = await axios.get(`${API_BASE}/status`);
          if (res.data.error) {
            setError(res.data.error);
            setStatus('error');
          } else if (!res.data.running) {
            setLeads(res.data.last_results || []);
            setStatus('done');
            clearInterval(interval);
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
      await axios.post(`${API_BASE}/scrape`, { nicho, cidade, estado, volume, delay });
    } catch (e: any) {
      setError(e.response?.data?.error || "Erro ao conectar com o servidor.");
      setStatus('error');
    }
  };

  const enrichLeads = async () => {
    if (leads.length === 0) return;
    try {
      setIsEnriching(true);
      setError(null);
      const res = await axios.post(`${API_BASE}/enrich`, { leads });
      setLeads(res.data);
    } catch (e: any) {
      setError(e.response?.data?.error || "Erro ao enriquecer dados com IA.");
    } finally {
      setIsEnriching(false);
    }
  };

  const getWaLink = (lead: Lead) => {
    const cleanNum = lead.Telefone.replace(/\D/g, '');
    const formattedNum = cleanNum.length <= 11 ? `55${cleanNum}` : cleanNum;
    const msg = waMessage.replace('[Empresa]', lead.Empresa);
    return `https://wa.me/${formattedNum}?text=${encodeURIComponent(msg)}`;
  };

  const exportToCSV = () => {
    if (leads.length === 0) return;
    const headers = ["Empresa", "Telefone", "Cidade", "Nicho", "Info"];
    const csvContent = [
      headers.join(","),
      ...leads.map(lead => [
        `"${lead.Empresa.replace(/"/g, '""')}"`,
        `"${lead.Telefone}"`,
        `"${lead.Cidade}"`,
        `"${lead.Nicho}"`,
        `"${lead.Info.replace(/"/g, '""')}"`
      ].join(","))
    ].join("\n");
    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.setAttribute("download", `leads_${nicho.replace(/\s+/g, '_')}.csv`);
    link.click();
  };

  return (
    <div className="min-h-screen flex flex-col md:flex-row bg-background text-white selection:bg-accent selection:text-background font-sans overflow-hidden">
      <div className="scan-line" />

      {/* HUD Sidebar */}
      <aside className="w-full md:w-72 border-r border-white/5 bg-surface/30 backdrop-blur-xl p-6 flex flex-col gap-8 z-10 shrink-0 h-screen overflow-y-auto custom-scrollbar">
        <header className="space-y-1">
          <div className="flex items-center gap-2">
            <Activity className="w-4 h-4 text-accent animate-pulse" />
            <h1 className="text-2xl font-black tracking-tighter text-white italic">SDR<span className="text-accent italic">_BOT</span></h1>
          </div>
          <p className="text-[10px] text-muted uppercase tracking-[0.4em] opacity-60">Sistema Operacional Online</p>
        </header>

        <div className="flex flex-col gap-6">
          <HudSection title="Segmentação de Busca">
            <div className="space-y-4">
              <div className="space-y-1">
                <label className="text-[9px] uppercase tracking-widest text-muted">Nicho de Atuação</label>
                <div className="relative group">
                  <Search className="absolute left-2 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-accent/50 group-focus-within:text-accent" />
                  <input
                    value={nicho} onChange={e => setNicho(e.target.value)}
                    className="w-full bg-background/50 border border-white/10 p-2 pl-8 focus:outline-none focus:border-accent/50 transition-all text-sm mono-telemetry"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div className="space-y-1">
                  <label className="text-[9px] uppercase tracking-widest text-muted">Cidade / Região</label>
                  <input
                    value={cidade} onChange={e => setCidade(e.target.value)}
                    className="w-full bg-background/50 border border-white/10 p-2 focus:outline-none focus:border-accent/50 transition-all text-sm mono-telemetry"
                  />
                </div>
                <div className="space-y-1">
                  <label className="text-[9px] uppercase tracking-widest text-muted">UF</label>
                  <input
                    value={estado} onChange={e => setEstado(e.target.value)}
                    className="w-full bg-background/50 border border-white/10 p-2 focus:outline-none focus:border-accent/50 transition-all text-sm mono-telemetry text-center uppercase"
                  />
                </div>
              </div>
            </div>
          </HudSection>

          <HudSection title="Configurações Técnicas">
            <div className="space-y-5 py-2">
              <div className="space-y-2">
                <div className="flex justify-between items-center text-[10px] font-bold">
                  <span className="text-accent mono-telemetry">{volume} LEADS</span>
                </div>
                <input
                  type="range" min="10" max="200" step="10"
                  value={volume} onChange={e => setVolume(Number(e.target.value))}
                  className="w-full h-1 bg-white/10 appearance-none cursor-pointer accent-accent"
                />
              </div>

              <div className="space-y-2">
                <div className="flex justify-between items-center text-[10px] font-bold">
                  <span className="text-muted">DELAY DE BUSCA</span>
                  <span className="text-accent mono-telemetry">{delay}s</span>
                </div>
                <input
                  type="range" min="1" max="10" step="0.5"
                  value={delay} onChange={e => setDelay(Number(e.target.value))}
                  className="w-full h-1 bg-white/10 appearance-none cursor-pointer accent-accent"
                />
              </div>
            </div>
          </HudSection>

          <HudSection title="Mensagem WhatsApp">
            <div className="space-y-2 py-1">
              <p className="text-[8px] text-muted italic">Use [Empresa] para o nome</p>
              <textarea
                value={waMessage} onChange={e => setWaMessage(e.target.value)}
                className="w-full bg-background/50 border border-white/10 p-2 focus:outline-none focus:border-accent/50 transition-all text-[10px] mono-telemetry h-20 resize-none"
              />
            </div>
          </HudSection>

          <button
            onClick={startScrape}
            disabled={status === 'running'}
            className="relative group bg-accent text-background font-black py-4 uppercase tracking-[0.2em] text-xs transition-all active:scale-95 disabled:opacity-30 tech-glow-hover overflow-hidden"
          >
            <div className="absolute inset-x-0 h-[100%] top-0 bg-white/10 translate-y-[-100%] group-hover:translate-y-0 transition-transform duration-500" />
            <span className="relative z-10 flex items-center justify-center gap-2">
              {status === 'running' ? (
                <> <Loader2 className="w-4 h-4 animate-spin" /> Processando... </>
              ) : (
                <> <Zap className="w-4 h-4 fill-current" /> Iniciar Varredura </>
              )}
            </span>
          </button>
        </div>

        {error && (
          <div className="mt-auto bg-red-500/5 border border-red-500/20 p-3 text-red-500 text-[10px] flex gap-2 items-start mono-telemetry leading-relaxed">
            <AlertCircle className="w-3.5 h-3.5 shrink-0" />
            <p>{error}</p>
          </div>
        )}
      </aside>

      {/* Main Grid Dash */}
      <main className="flex-1 bg-background/80 p-6 md:p-10 lg:p-12 overflow-y-auto custom-scrollbar relative">
        <header className="flex flex-col md:flex-row justify-between items-start md:items-end gap-6 mb-16 max-w-7xl mx-auto">
          <div className="relative">
            <div className="flex items-end gap-4">
              <h2 className="text-6xl font-black tracking-tighter uppercase italic leading-none">
                Leads
              </h2>
              <div className="flex flex-col">
                <span className="text-accent mono-telemetry text-xl font-bold leading-none">{leads.length}</span>
                <span className="text-[10px] text-muted tracking-widest uppercase">Detectados</span>
              </div>
            </div>
            <div className="h-0.5 w-32 bg-accent mt-4" />
          </div>

          {leads.length > 0 && (
            <div className="flex gap-2">
              <button
                onClick={enrichLeads}
                disabled={leads.length === 0 || isEnriching}
                className="flex items-center gap-3 text-[10px] font-bold uppercase tracking-[0.3em] text-accent hover:text-white transition-all border border-accent/20 px-6 py-3 bg-accent/5 disabled:opacity-30"
              >
                {isEnriching ? <Loader2 className="w-4 h-4 animate-spin" /> : <Zap className="w-4 h-4" />}
                {isEnriching ? "IA Processando..." : "Enriquecer com IA"}
              </button>
              <button
                onClick={exportToCSV}
                className="flex items-center gap-3 text-[10px] font-bold uppercase tracking-[0.3em] text-muted hover:text-accent transition-all border border-white/10 px-6 py-3 bg-surface/20"
              >
                <Download className="w-4 h-4" /> Exportar Dados (CSV)
              </button>
            </div>
          )}
        </header>

        <div className="grid grid-cols-1 xl:grid-cols-2 gap-4 max-w-7xl mx-auto">
          <AnimatePresence mode='popLayout'>
            {leads.map((lead, i) => (
              <motion.div
                key={`${lead.Empresa}-${i}`}
                initial={{ opacity: 0, y: 10, scale: 0.98 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                transition={{ delay: i * 0.03, duration: 0.4 }}
                className="group relative tech-border bg-surface/10 hover:bg-surface/30 p-5 flex gap-4 tech-glow-hover transition-all overflow-hidden"
              >
                <div className="hud-tl opacity-0 group-hover:opacity-100 transition-opacity" />
                <div className="hud-tr opacity-0 group-hover:opacity-100 transition-opacity" />
                <div className="hud-bl opacity-0 group-hover:opacity-100 transition-opacity" />
                <div className="hud-br opacity-0 group-hover:opacity-100 transition-opacity" />

                <div className="flex-1 min-w-0 flex flex-col justify-between">
                  <div className="min-w-0">
                    <h3 className="text-base font-bold tracking-tight uppercase leading-tight mb-2 group-hover:text-accent transition-colors truncate">
                      {lead.Empresa}
                    </h3>
                    <div className="flex items-center gap-2 text-[9px] mono-telemetry text-muted overflow-hidden whitespace-nowrap">
                      <span className="flex items-center gap-1 shrink-0"><Target className="w-3 h-3 text-accent" /> {lead.Nicho}</span>
                      <span className="w-1 h-1 bg-white/20 rounded-full shrink-0" />
                      <span className="flex items-center gap-1 truncate"><MapPin className="w-3 h-3" /> {lead.Cidade}</span>
                    </div>
                  </div>

                  <div className="text-[8px] text-muted/50 uppercase tracking-widest truncate border-t border-white/5 pt-2 mt-2 flex flex-wrap gap-2">
                    {lead.dores ? lead.dores.map((dor, index) => (
                      <span key={index} className="bg-accent/10 text-accent px-1.5 py-0.5 rounded-sm">{dor}</span>
                    )) : lead.Info}
                  </div>
                </div>

                <div className="w-px bg-white/10 relative self-stretch shrink-0">
                  <div className="absolute top-1/2 -translate-y-1/2 left-[-1px] w-0.5 h-6 bg-accent/50" />
                </div>

                <div className="flex flex-col justify-center items-end shrink-0 w-[120px] min-w-0 overflow-hidden">
                  <div className="flex flex-col items-end mb-2">
                    <span className="text-[7px] text-muted uppercase tracking-[0.2em] font-bold">Contato Direto</span>
                    <div className="text-sm font-bold mono-telemetry text-accent leading-none truncate w-full text-right">
                      {lead.Telefone}
                    </div>
                    {lead.tipo_tel && (
                      <span className="text-[6px] text-accent/60 uppercase mt-0.5">{lead.tipo_tel}</span>
                    )}
                  </div>

                  {lead.decisor && (
                    <div className="text-[7px] text-muted text-right mb-2">
                      <span className="block opacity-50 uppercase">Provável Decisor:</span>
                      <span className="text-white font-bold">{lead.decisor}</span>
                    </div>
                  )}

                  {lead.Telefone !== "Não identificado" && (
                    <a
                      href={getWaLink(lead)}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="w-full bg-green-500/10 hover:bg-green-500/20 border border-green-500/30 text-green-500 text-[9px] font-black py-2 rounded-sm transition-all flex items-center justify-center gap-1 uppercase tracking-tighter"
                    >
                      <Zap className="w-3 h-3 fill-current" /> WhatsApp
                    </a>
                  )}
                </div>
              </motion.div>
            ))}
          </AnimatePresence>

          {status === 'idle' && (
            <div className="col-span-full h-80 flex flex-col items-center justify-center tech-border border-dashed border-white/10 bg-surface/5 opacity-50">
              <motion.div
                animate={{ rotate: 360 }}
                transition={{ duration: 20, repeat: Infinity, ease: 'linear' }}
                className="relative w-20 h-20 border-2 border-accent/20 rounded-full border-t-accent flex items-center justify-center p-4 mb-6"
              >
                <Search className="w-8 h-8 opacity-20" />
              </motion.div>
              <p className="text-xs font-bold uppercase tracking-[0.5em] text-muted">Aguardando parâmetros de busca...</p>
            </div>
          )}

          {status === 'running' && leads.length === 0 && (
            <div className="col-span-full h-80 flex flex-col items-center justify-center">
              <div className="relative w-16 h-16 flex items-center justify-center">
                <div className="absolute inset-0 border-2 border-accent/30 rounded-full animate-ping" />
                <div className="absolute inset-0 border-b-2 border-accent rounded-full animate-spin" />
                <Zap className="w-8 h-8 text-accent animate-pulse" />
              </div>
              <p className="text-sm font-bold uppercase tracking-[0.5em] text-accent mt-8 animate-pulse">Varrendo Google Maps...</p>
              <div className="mt-4 flex gap-1">
                {[1, 2, 3].map(i => (
                  <motion.div
                    key={i}
                    animate={{ height: [4, 12, 4] }}
                    transition={{ repeat: Infinity, duration: 1, delay: i * 0.2 }}
                    className="w-1 bg-accent/50"
                  />
                ))}
              </div>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
