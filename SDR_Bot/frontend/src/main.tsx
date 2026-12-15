import { StrictMode, useCallback, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import axios from 'axios'
import { Loader2 } from 'lucide-react'
import './index.css'
import App from './App.tsx'
import Login from './Login.tsx'
import { API_BASE } from './lead'

type Sessao = { estado: 'carregando' } | { estado: 'fora' } | { estado: 'dentro'; usuario: string | null; obrigatorio: boolean }

const SESSAO_EXPIRADA = 'raspador:sessao-expirada'

// Qualquer chamada recusada por falta de login (sessão vencida, logout em outra aba) volta para a tela de login
axios.interceptors.response.use(undefined, error => {
  const url: string = error?.config?.url ?? ''
  if (error?.response?.status === 401 && !url.endsWith('/login')) {
    window.dispatchEvent(new Event(SESSAO_EXPIRADA))
  }
  return Promise.reject(error)
})

function Raiz() {
  const [sessao, setSessao] = useState<Sessao>({ estado: 'carregando' })

  useEffect(() => {
    axios.get(`${API_BASE}/sessao`)
      .then(res => setSessao(res.data.autenticado
        ? { estado: 'dentro', usuario: res.data.usuario, obrigatorio: res.data.login_obrigatorio }
        : { estado: 'fora' }))
      .catch(() => setSessao({ estado: 'dentro', usuario: null, obrigatorio: false })) // servidor fora: o app mostra o erro
    const expirou = () => setSessao({ estado: 'fora' })
    window.addEventListener(SESSAO_EXPIRADA, expirou)
    return () => window.removeEventListener(SESSAO_EXPIRADA, expirou)
  }, [])

  const sair = useCallback(async () => {
    await axios.post(`${API_BASE}/logout`).catch(() => undefined)
    setSessao({ estado: 'fora' })
  }, [])

  if (sessao.estado === 'carregando') {
    return (
      <div className="min-h-screen flex items-center justify-center bg-background">
        <Loader2 className="w-6 h-6 text-accent animate-spin" />
      </div>
    )
  }
  if (sessao.estado === 'fora') {
    return <Login onSuccess={usuario => setSessao({ estado: 'dentro', usuario, obrigatorio: true })} />
  }
  return <App usuario={sessao.usuario} onLogout={sessao.obrigatorio ? sair : undefined} />
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Raiz />
  </StrictMode>,
)
