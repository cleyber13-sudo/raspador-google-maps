import axios from 'axios';

// Fix #12: usar variável de ambiente do Vite para permitir deploy em produção
export const API_BASE: string = import.meta.env.VITE_API_BASE ?? "http://localhost:5000/api";

export interface Lead {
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
  status?: string;
  email?: string;
  reviews?: string[];
  reclamacao?: string;
  nota_google?: string;
  avaliacoes_google?: string;
  categoria_google?: string;
  endereco?: string;
  maps_url?: string;
  cnpj?: string;
  razao_social?: string;
  data_abertura?: string;
  perfil_sem_dono?: boolean | null;
  situacao_google?: string | null;
  diagnostico_site?: string | null;
  ultimo_contato?: string | null;
  proximo_contato?: string | null;
  anotacoes?: string | null;
  // Campos com "_" são calculados pelo servidor e não ficam no banco
  _telefone_anterior?: string; // a busca de contatos pode trocar o telefone
  _pontuacao?: number;
  _motivos?: string[];
}

export const errorMessage = (e: unknown, fallback: string): string =>
  (axios.isAxiosError(e) && e.response?.data?.error) || fallback;

/** O valor, ou "" se for um marcador de ausência. */
export const known = (value?: string | null): string =>
  !value || value === 'Não identificado' || value === 'Sem site' ? '' : value;

// Só os dígitos, sem o DDI 55 (que também é DDD: por isso a checagem de tamanho)
export const phoneDigits = (phone?: string | null): string => {
  const digits = (phone || '').replace(/\D/g, '');
  return digits.startsWith('55') && digits.length >= 12 ? digits.slice(2) : digits;
};

export const formatPhone = (phone?: string): string => {
  const d = phoneDigits(phone);
  if ((d.length !== 10 && d.length !== 11) || d.startsWith('0')) return phone || '';
  return `(${d.slice(0, 2)}) ${d.slice(2, -4)}-${d.slice(-4)}`;
};

export const formatCnpj = (cnpj: string): string =>
  cnpj.replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, '$1.$2.$3/$4-$5');

/** "2026-12-15" -> "15/12/2026", sem passar por fuso horário. */
export const formatDay = (day: string): string => day.slice(0, 10).split('-').reverse().join('/');

export const isSameLead = (original: Lead, updated: Lead): boolean => {
  const name = (l: Lead) => (l.empresa || '').toLowerCase().trim();
  if (name(original) !== name(updated)) return false;
  const updatedPhone = '_telefone_anterior' in updated ? updated._telefone_anterior : updated.telefone;
  return phoneDigits(original.telefone) === phoneDigits(updatedPhone);
};

export const hasComplaint = (lead: Lead): boolean =>
  !!known(lead.reclamacao) && !/^sem reclamaç/i.test(lead.reclamacao || '');

// --- Mensagens de WhatsApp: um modelo geral e, se quiser, um por nicho ---

export type Templates = Record<string, string>;
export const GENERAL = '';
export const DEFAULT_TEMPLATES: Templates = {
  [GENERAL]: 'Olá[, Decisor]! Vi a [Empresa] no Google e gostaria de conversar.',
};
const TEMPLATES_KEY = 'sdrbot.mensagens';

export const loadTemplates = (): Templates => {
  try {
    return { ...DEFAULT_TEMPLATES, ...JSON.parse(localStorage.getItem(TEMPLATES_KEY) || '{}') };
  } catch {
    return DEFAULT_TEMPLATES;
  }
};

export const saveTemplates = (templates: Templates) =>
  localStorage.setItem(TEMPLATES_KEY, JSON.stringify(templates));

/**
 * Preenche o modelo. O que vier junto do nome do campo, dentro dos colchetes, só aparece
 * se houver o dado: "Olá[, Decisor]!" vira "Olá, Ana!" ou "Olá!".
 */
export const fillTemplate = (template: string, lead: Lead): string => {
  const values: Record<string, string> = {
    Empresa: lead.empresa || '',
    Cidade: lead.cidade || '',
    Decisor: known(lead.decisor).split(/[\s(]/)[0],
    Dor: (lead.dores?.[0] || '').replace(/^\p{Lu}(?=\p{Ll})/u, c => c.toLowerCase()).replace(/\.$/, ''),
  };
  return template.replace(/\[([^[\]]*)\]/g, (whole, inner: string) => {
    const field = Object.keys(values).find(f => new RegExp(`(^|\\P{L})${f}($|\\P{L})`, 'u').test(inner));
    if (!field) return whole;
    return values[field] ? inner.replace(field, () => values[field]) : '';
  }).replace(/ {2,}/g, ' ').trim();
};

export const whatsappLink = (lead: Lead, templates: Templates): string => {
  const digits = phoneDigits(lead.telefone);
  const template = templates[(lead.nicho || '').toLowerCase().trim()] || templates[GENERAL];
  return `https://wa.me/55${digits}?text=${encodeURIComponent(fillTemplate(template, lead))}`;
};

// --- Planilha ---

const csvCell = (value: unknown): string => {
  const text = String(value ?? '');
  // O Excel executa células que começam com estes sinais; os dados vêm de terceiros
  const safe = /^[=+\-@\t\r]/.test(text) ? `'${text}` : text;
  return `"${safe.replace(/"/g, '""')}"`;
};

export const downloadCSV = (leads: Lead[], name: string) => {
  const columns: [string, (l: Lead) => unknown][] = [
    ['Pontuação', l => l._pontuacao], ['Motivos', l => l._motivos?.join('; ')], ['Empresa', l => l.empresa], ['Telefone', l => formatPhone(l.telefone)],
    ['Tipo', l => l.tipo_tel], ['Cidade', l => l.cidade], ['Estado', l => l.estado], ['Endereço', l => l.endereco],
    ['Nicho', l => l.nicho], ['Website', l => l.website], ['Instagram', l => l.instagram],
    ['Diagnóstico do Site', l => l.diagnostico_site], ['Decisor', l => l.decisor], ['Email', l => l.email], ['CNPJ', l => l.cnpj && formatCnpj(l.cnpj)],
    ['Razão Social', l => l.razao_social], ['Nota Google', l => l.nota_google],
    ['Dores', l => (l.dores || []).join('; ')], ['Reclamacao', l => l.reclamacao], ['Status', l => l.status || 'Novo'],
    ['Último Contato', l => l.ultimo_contato && new Date(l.ultimo_contato).toLocaleDateString('pt-BR')],
    ['Próximo Contato', l => l.proximo_contato && formatDay(l.proximo_contato)], ['Anotações', l => l.anotacoes],
  ];
  const rows = [columns.map(([title]) => csvCell(title)), ...leads.map(l => columns.map(([, get]) => csvCell(get(l))))];
  const blob = new Blob([`\uFEFF${rows.map(r => r.join(',')).join('\n')}`], { type: 'text/csv;charset=utf-8;' });
  const link = document.createElement('a');
  link.href = URL.createObjectURL(blob);
  link.setAttribute('download', `leads_${name.replace(/\s+/g, '_') || 'export'}.csv`);
  link.click();
  URL.revokeObjectURL(link.href);
};
