import { useState } from 'react';
import type { FormEvent } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Activity, AlertCircle, ArrowRight, Eye, EyeOff, Loader2, Lock, MapPin, Sparkles, Target, User } from 'lucide-react';
import axios from 'axios';
import { API_BASE, errorMessage } from './lead';

const DESTAQUES = [
  { icon: MapPin, titulo: 'Google Maps', texto: 'Empresas por nicho, cidade e bairro' },
  { icon: Sparkles, titulo: 'Enriquecimento com IA', texto: 'Dores, decisor e diagnóstico do site' },
  { icon: Target, titulo: 'Leads qualificados', texto: 'Pontuação e retornos organizados' },
];

export default function Login({ onSuccess }: { onSuccess: (usuario: string | null) => void }) {
  const [usuario, setUsuario] = useState('');
  const [senha, setSenha] = useState('');
  const [lembrar, setLembrar] = useState(true);
  const [mostrarSenha, setMostrarSenha] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  const entrar = async (e: FormEvent) => {
    e.preventDefault();
    if (!usuario.trim() || !senha) {
      setErro('Preencha usuário e senha.');
      return;
    }
    setEnviando(true);
    setErro(null);
    try {
      const res = await axios.post(`${API_BASE}/login`, { usuario, senha, lembrar });
      onSuccess(res.data.usuario);
    } catch (err) {
      setErro(errorMessage(err, 'Não foi possível entrar. Verifique a conexão.'));
      setSenha('');
    } finally {
      setEnviando(false);
    }
  };

  return (
    <div className="min-h-screen flex bg-background font-sans">
      {/* Painel da marca */}
      <div className="hidden lg:flex relative w-[46%] overflow-hidden bg-gradient-to-br from-indigo-700 via-accent to-violet-600 text-white">
        <div className="absolute -top-32 -left-32 w-96 h-96 rounded-full bg-white/10 blur-3xl" />
        <div className="absolute bottom-[-8rem] right-[-6rem] w-[28rem] h-[28rem] rounded-full bg-violet-400/30 blur-3xl" />
        <div
          className="absolute inset-0 opacity-[0.07]"
          style={{ backgroundImage: 'radial-gradient(circle at 1px 1px, white 1px, transparent 0)', backgroundSize: '28px 28px' }}
        />

        <div className="relative z-10 flex flex-col justify-between p-14 w-full">
          <div className="flex items-center gap-3">
            <div className="w-11 h-11 bg-white/15 backdrop-blur rounded-xl flex items-center justify-center ring-1 ring-white/25">
              <Activity className="w-6 h-6" />
            </div>
            <span className="text-xl font-black tracking-tight italic">SDR<span className="ml-1 text-indigo-200">BOT</span></span>
          </div>

          <div>
            <motion.h2
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.6 }}
              className="text-4xl xl:text-5xl font-black leading-[1.1] tracking-tight max-w-lg"
            >
              Seus próximos clientes estão no mapa.
            </motion.h2>
            <p className="mt-5 text-indigo-100/90 text-lg max-w-md">
              Encontre, qualifique e organize leads locais em um só lugar.
            </p>

            <div className="mt-10 space-y-3 max-w-md">
              {DESTAQUES.map(({ icon: Icon, titulo, texto }, i) => (
                <motion.div
                  key={titulo}
                  initial={{ opacity: 0, x: -16 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: 0.25 + i * 0.12, duration: 0.5 }}
                  className="flex items-center gap-4 rounded-2xl bg-white/10 backdrop-blur-sm ring-1 ring-white/15 px-5 py-4"
                >
                  <div className="w-10 h-10 rounded-xl bg-white/15 flex items-center justify-center shrink-0">
                    <Icon className="w-5 h-5" />
                  </div>
                  <div>
                    <p className="font-bold text-sm">{titulo}</p>
                    <p className="text-indigo-100/80 text-sm">{texto}</p>
                  </div>
                </motion.div>
              ))}
            </div>
          </div>

          <p className="text-indigo-200/70 text-xs">Acesso restrito · uso pessoal</p>
        </div>
      </div>

      {/* Formulário */}
      <div className="flex-1 flex items-center justify-center p-6 sm:p-12">
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5 }}
          className="w-full max-w-sm"
        >
          <div className="lg:hidden flex items-center gap-3 mb-10">
            <div className="w-10 h-10 bg-accent rounded-xl flex items-center justify-center shadow-lg shadow-accent/20">
              <Activity className="w-6 h-6 text-white" />
            </div>
            <span className="text-xl font-black tracking-tight italic text-slate-900">SDR<span className="text-accent ml-1">BOT</span></span>
          </div>

          <h1 className="text-3xl font-black tracking-tight text-slate-900">Bem-vindo de volta</h1>
          <p className="mt-2 text-muted">Entre para acessar o raspador.</p>

          <form onSubmit={entrar} className="mt-9 space-y-5" noValidate>
            <div>
              <label htmlFor="usuario" className="block text-xs font-bold uppercase tracking-[0.12em] text-slate-500 mb-2">Usuário</label>
              <div className="relative group">
                <User className="absolute left-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400 group-focus-within:text-accent transition-colors" />
                <input
                  id="usuario"
                  autoComplete="username"
                  autoFocus
                  value={usuario}
                  onChange={e => setUsuario(e.target.value)}
                  className="w-full bg-white border border-slate-200 rounded-xl py-3 pl-11 pr-4 text-slate-900 shadow-saas placeholder:text-slate-400 focus:outline-none focus:border-accent focus:ring-4 focus:ring-accent/10 transition-all"
                  placeholder="seu usuário"
                />
              </div>
            </div>

            <div>
              <label htmlFor="senha" className="block text-xs font-bold uppercase tracking-[0.12em] text-slate-500 mb-2">Senha</label>
              <div className="relative group">
                <Lock className="absolute left-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400 group-focus-within:text-accent transition-colors" />
                <input
                  id="senha"
                  type={mostrarSenha ? 'text' : 'password'}
                  autoComplete="current-password"
                  value={senha}
                  onChange={e => setSenha(e.target.value)}
                  className="w-full bg-white border border-slate-200 rounded-xl py-3 pl-11 pr-12 text-slate-900 shadow-saas placeholder:text-slate-400 focus:outline-none focus:border-accent focus:ring-4 focus:ring-accent/10 transition-all"
                  placeholder="••••••••"
                />
                <button
                  type="button"
                  onClick={() => setMostrarSenha(v => !v)}
                  className="absolute right-2 top-1/2 -translate-y-1/2 p-2 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition-colors"
                  aria-label={mostrarSenha ? 'Esconder senha' : 'Mostrar senha'}
                >
                  {mostrarSenha ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <label className="flex items-center gap-2.5 text-sm text-slate-600 select-none cursor-pointer">
              <input
                type="checkbox"
                checked={lembrar}
                onChange={e => setLembrar(e.target.checked)}
                className="w-4 h-4 rounded border-slate-300 text-accent accent-accent focus:ring-accent/30"
              />
              Manter conectado por 30 dias
            </label>

            <AnimatePresence>
              {erro && (
                <motion.div
                  initial={{ opacity: 0, height: 0 }}
                  animate={{ opacity: 1, height: 'auto' }}
                  exit={{ opacity: 0, height: 0 }}
                  className="overflow-hidden"
                >
                  <div role="alert" className="flex items-center gap-2.5 rounded-xl border border-danger/20 bg-red-50 px-4 py-3 text-sm font-medium text-red-700">
                    <AlertCircle className="w-4 h-4 shrink-0" />
                    {erro}
                  </div>
                </motion.div>
              )}
            </AnimatePresence>

            <button
              type="submit"
              disabled={enviando}
              className="group w-full flex items-center justify-center gap-2 rounded-xl bg-accent py-3.5 font-bold text-white shadow-lg shadow-accent/25 hover:bg-accent-dark active:scale-[0.99] disabled:opacity-70 disabled:cursor-wait transition-all"
            >
              {enviando ? (
                <><Loader2 className="w-4 h-4 animate-spin" /> Entrando...</>
              ) : (
                <>Entrar <ArrowRight className="w-4 h-4 group-hover:translate-x-0.5 transition-transform" /></>
              )}
            </button>
          </form>
        </motion.div>
      </div>
    </div>
  );
}
