-- Rodar uma vez no Supabase: SQL Editor > New query > colar > Run.
-- Só acrescenta colunas; não altera nem apaga nenhum dado.
alter table leads add column if not exists place_id text;
alter table leads add column if not exists maps_url text;
alter table leads add column if not exists endereco text;
alter table leads add column if not exists cnpj text;
alter table leads add column if not exists razao_social text;
alter table leads add column if not exists data_abertura date;
alter table leads add column if not exists ultimo_contato timestamptz;
alter table leads add column if not exists proximo_contato date;
alter table leads add column if not exists anotacoes text;
create index if not exists leads_proximo_contato_idx on leads (proximo_contato);
