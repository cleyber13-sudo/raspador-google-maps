# Instalação numa VPS (Ubuntu/Debian com nginx e PM2)

O raspador roda em três partes:

| Parte | Onde fica | Quem cuida |
|---|---|---|
| Tela virtual (Xvfb) | `:99` | PM2, processo `raspador-tela` |
| API Flask + worker | `127.0.0.1:5000` | PM2, processo `raspador` |
| Front-end React | `frontend/dist` | nginx, com `/api` repassado ao Flask |

O Chrome abre **com janela** dentro da tela virtual: sem janela, o Google Maps mostra
bem menos empresas e nenhuma avaliação.

## 1. Código e dependências

```bash
git clone https://github.com/cleyber13-sudo/raspador-google-maps.git /www/wwwroot/raspador
bash /www/wwwroot/raspador/SDR_Bot/deploy/instalar_vps.sh
```

O script instala o Xvfb e o Google Chrome, cria o `venv`, compila o front-end e
sobe os dois processos no PM2. Rode de novo para atualizar, depois de um `git pull`.

## 2. Banco (Supabase)

No SQL Editor do Supabase, rode na ordem: `sql/000_criar_tabela.sql`,
`sql/001_melhorias.sql` e `sql/002_qualificacao.sql`.

**Supabase compartilhado com outro sistema:** use uma tabela com nome próprio.
Troque `leads` pelo nome escolhido nos três arquivos e coloque no `.env`
`SUPABASE_TABLE=<nome>`. A tabela fica com RLS ligado, então a chave pública
(anon) do outro sistema não enxerga os leads. Por isso o `.env` do raspador usa a
chave **service_role**, que só fica no servidor.

## 3. Configuração (`SDR_Bot/.env`)

Veja `.env.example`. Na VPS, `SUPABASE_URL` pode ser o endereço interno do
Supabase (ex.: `http://127.0.0.1:8000`), sem passar pela internet.
Depois de alterar: `pm2 restart raspador --update-env`.

## 4. Login

Preencha no `.env` `RASPADOR_USUARIO`, `RASPADOR_SENHA_HASH`, `SECRET_KEY` e
`SESSION_COOKIE_SECURE=1` (veja `.env.example`). Com isso, o app abre numa tela
de login e todas as rotas `/api` exigem sessão. Cinco senhas erradas bloqueiam o
IP por 15 minutos. **Não publique o site sem preencher esses campos**: sem eles a
API fica aberta.

Trocar a senha: gere um novo hash, troque no `.env` e rode
`pm2 restart raspador --update-env`.

## 5. nginx e HTTPS

Crie o site do subdomínio (no aaPanel: Website > Add site), emita o SSL e cole
no bloco HTTPS os trechos de `deploy/nginx.conf.exemplo`.

## Comandos úteis

```bash
pm2 logs raspador         # acompanhar o que o raspador está fazendo
pm2 restart raspador      # reiniciar a API
```
