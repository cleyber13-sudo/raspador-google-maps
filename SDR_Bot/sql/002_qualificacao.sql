-- Rodar uma vez no Supabase, depois do 001: SQL Editor > New query > colar > Run.
-- Só acrescenta colunas; não altera nem apaga nenhum dado.
alter table leads add column if not exists perfil_sem_dono boolean;
alter table leads add column if not exists situacao_google text;
alter table leads add column if not exists diagnostico_site text;
