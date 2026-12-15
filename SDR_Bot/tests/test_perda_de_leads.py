"""Testes do caminho dos leads até o banco. Sem rede: Supabase, Maps, sites e IA são simulados.

Rodar, na pasta SDR_Bot:  python -m unittest discover tests
"""

import os
import re
import sys
import tempfile
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlsplit

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_cwd = os.getcwd()
os.chdir(tempfile.mkdtemp())  # o banco de tarefas usa caminho relativo
import database as db  # noqa: E402
os.chdir(_cwd)
import enrichment  # noqa: E402
import main  # noqa: E402
import server  # noqa: E402
import supabase_client as supa  # noqa: E402
import workers  # noqa: E402

server.app.config["LOGIN_OBRIGATORIO"] = False  # aqui se testa o caminho dos leads, não o login
from utils import format_phone, is_mobile_brazil, normalize_lead, phone_variants  # noqa: E402

PAYLOAD = {"nicho": "Dentista", "cidade": "Fortaleza", "estado": "CE"}


class FakeSupabase:
    """Imita o PostgREST no que o sistema usa, com UNIQUE em telefone."""

    def __init__(self, *rows, missing=()):
        self.missing = set(missing)  # colunas que não existem nesta tabela
        self.rows = []
        self.down = False
        for row in rows:
            self._add(row)

    def _add(self, row):
        self.rows.append({"id": len(self.rows) + 1, **row})

    @staticmethod
    def _response(status, body=None):
        return mock.Mock(status_code=status, text="", json=lambda: body)

    @staticmethod
    def _matches(row, key, expr):
        value = row.get(key)
        if expr == "is.null":
            return value is None
        if expr.startswith("in."):
            return value in re.findall(r'"([^"]*)"', expr)
        return str(value) == expr.removeprefix("eq.")

    def request(self, method, url, params=None, json=None, **_):
        if self.down:
            return self._response(500)
        # Passa pela codificação real da URL, que era onde o "&" quebrava
        full = requests.Request(method, url, params=params).prepare().url
        query = {k: v[0] for k, v in parse_qs(urlsplit(full).query).items()}
        filters = {k: v for k, v in query.items() if k not in ("select", "on_conflict", "limit")}
        used = set(query["select"].split(",")) if method == "GET" else {k for r in (json if method == "POST" else [json]) for k in r}
        if used & self.missing:
            return self._response(400)
        if method == "POST":
            taken = {r["telefone"] for r in self.rows}
            for row in json:
                if row["telefone"] not in taken:
                    self._add(row)
            return self._response(201)
        found = [r for r in self.rows if all(self._matches(r, k, v) for k, v in filters.items())]
        if method == "PATCH":
            phone = json.get("telefone")
            if phone and any(r["telefone"] == phone for r in self.rows if r not in found):
                return self._response(409)
            for row in found:
                row.update(json)
        return self._response(200, found)


class Base(unittest.TestCase):
    def use(self, *rows, missing=()):
        self.api = FakeSupabase(*rows, missing=missing)
        supa._missing.update(columns=frozenset(supa.NEW_COLUMNS), checked_at=None)
        for p in (
            mock.patch.object(supa, "SUPABASE_URL", "http://supabase.test"),
            mock.patch.object(supa, "SUPABASE_KEY", "chave"),
            mock.patch.object(supa.requests, "request", self.api.request),
            mock.patch("time.sleep"),
            mock.patch("builtins.print"),
            mock.patch.object(enrichment, "visit_website", return_value={}),
            mock.patch.object(enrichment.google_places, "fetch_reviews", return_value={}),
            mock.patch.object(enrichment, "_try_discover_instagram_from_google"),
        ):
            p.start()
            self.addCleanup(p.stop)
        return self.api

    def maps_returns(self, *searches):
        """Um valor por busca: lista de leads ou exceção."""
        bot = mock.MagicMock()
        self.bot = bot.return_value.__enter__.return_value
        self.bot.run.side_effect = searches
        p = mock.patch.object(workers, "GoogleMapsScraper", bot)
        p.start()
        self.addCleanup(p.stop)

    def execute(self, task_type, payload, task_id=None):
        task_id = task_id or db.add_task(task_type, payload)
        workers.execute(db.get_task(task_id))
        return db.get_task(task_id)

    def instagram_returns(self, whatsapp):
        scraper = mock.MagicMock()
        scraper.return_value.extract_instagram_data.return_value = {"whatsapp": whatsapp}
        p = mock.patch.object(enrichment, "SocialScraper", scraper)
        p.start()
        self.addCleanup(p.stop)
        return scraper

    def ai_returns(self, answers):
        p = mock.patch.object(enrichment, "_call_openai", return_value=answers)
        p.start()
        self.addCleanup(p.stop)


class Telefones(unittest.TestCase):
    def test_formato_unico(self):
        for raw in ("(85) 99999-0000", "85999990000", "+55 85 99999-0000", "5585999990000"):
            self.assertEqual(format_phone(raw), "5585999990000")

    def test_ddd_55_nao_e_confundido_com_ddi(self):
        self.assertEqual(format_phone("(55) 99999-0000"), "5555999990000")
        self.assertTrue(is_mobile_brazil("55999990000"))

    def test_0800_e_ausente(self):
        self.assertEqual(format_phone("0800 123 4567"), "08001234567")
        self.assertEqual(format_phone("Não identificado"), "Não identificado")
        self.assertEqual(phone_variants(None), [])

    def test_lista_padrao_nao_e_compartilhada(self):
        normalize_lead({})["dores"].append("x")
        self.assertEqual(normalize_lead({})["dores"], [])


class Varredura(Base):
    def test_nova_varredura_preserva_o_trabalho_feito(self):
        for saved_phone in ("5585999990000", "(85) 99999-0000", "85999990000"):
            with self.subTest(saved_phone):
                api = self.use({"empresa": "A", "telefone": saved_phone, "status": "Agendado",
                                "decisor": "Ana", "email": "a@a.com", "dores": ["x"]})
                self.maps_returns([{"empresa": "A", "telefone": "(85) 99999-0000", "nota_google": "4,9"}])
                self.execute("scrape", PAYLOAD)
                self.assertEqual(len(api.rows), 1)
                row = api.rows[0]
                self.assertEqual((row["status"], row["decisor"], row["email"], row["dores"]),
                                 ("Agendado", "Ana", "a@a.com", ["x"]))
                self.assertEqual(row["nota_google"], "4,9")

    def test_lead_novo_entra_completo(self):
        api = self.use()
        self.maps_returns([{"empresa": "A", "telefone": "(85) 99999-0000"}, {"empresa": "Sem tel"}])
        self.execute("scrape", PAYLOAD)
        self.assertEqual([(r["telefone"], r["status"]) for r in api.rows], [("5585999990000", "Novo")])

    def test_avisa_quando_o_banco_nao_salva(self):
        self.use().down = True
        self.maps_returns([{"empresa": "A", "telefone": "(85) 99999-0000"}])
        self.assertIn("1 lead(s) não foram salvos", self.execute("scrape", PAYLOAD)["status_message"])


class FluxoCompleto(Base):
    def test_falha_do_maps_vai_para_nova_tentativa(self):
        self.use()
        self.maps_returns(RuntimeError("maps caiu"))
        task = self.execute("fullflow", PAYLOAD)["id"]
        self.assertEqual(db.get_task(task)["status"], "pending")
        for _ in range(3):
            self.maps_returns(RuntimeError("maps caiu"))
            self.execute("fullflow", PAYLOAD, task)
        self.assertEqual(db.get_task(task)["status"], "failed")

    def test_whatsapp_novo_atualiza_sem_duplicar_e_sem_perder_leads(self):
        api = self.use()
        self.maps_returns([
            {"empresa": "Silva & Souza", "telefone": "(85) 3222-0000", "instagram": "https://instagram.com/s"},
            {"empresa": "B", "telefone": "(85) 3222-1111"},
        ])
        scraper = self.instagram_returns("5585988887777")
        self.ai_returns([{"empresa": "silva & souza", "decisor": "Inventado", "dores": ["x"],
                          "reclamacao": "Inventada"}])
        statuses = []
        original = db.update_task
        with mock.patch.object(db, "update_task",
                               side_effect=lambda *a, **k: (statuses.append(k.get("status")), original(*a, **k))):
            result = self.execute("fullflow", PAYLOAD)
        self.assertEqual(len(api.rows), 2)
        self.assertEqual((api.rows[0]["telefone"], api.rows[0]["dores"], api.rows[0]["tipo_tel"]),
                         ("5585988887777", ["x"], "Celular"))
        # Sem avaliações reais nem CNPJ, a IA não pode criar decisor ou reclamação
        self.assertEqual((api.rows[0]["decisor"], api.rows[0]["reclamacao"]),
                         ("Não identificado", "Sem reclamações recorrentes"))
        self.assertEqual(len(result["results"]), 2)  # o lead sem resposta da IA continua na lista
        self.assertIn("1 lead(s) ficaram sem resposta", result["status_message"])
        self.assertEqual(statuses.count("completed"), 1)  # não "conclui" entre as fases
        scraper.return_value.close.assert_called_once()


class InstagramEIA(Base):
    LEAD = {"empresa": "Silva & Souza", "telefone": "(85) 3222-0000", "instagram": "https://instagram.com/s"}

    def test_busca_avulsa_grava_o_whatsapp_e_informa_o_telefone_anterior(self):
        api = self.use({**self.LEAD, "status": "Contatado"})
        self.instagram_returns("85988887777")
        task = self.execute("instagram", {"leads": [{**self.LEAD, "status": "Novo"}]})["id"]
        self.assertEqual([(r["telefone"], r["status"]) for r in api.rows], [("5585988887777", "Contatado")])
        self.assertNotIn("_telefone_anterior", api.rows[0])
        self.assertEqual(db.get_task(task)["results"][0]["_telefone_anterior"], "(85) 3222-0000")

    def test_fixo_citado_no_instagram_nao_substitui_o_do_google(self):
        api = self.use({**self.LEAD})
        self.instagram_returns("551141170000")
        self.execute("instagram", {"leads": [self.LEAD]})
        self.assertEqual(api.rows[0]["telefone"], "558532220000")

    def test_site_e_receita_completam_o_lead(self):
        api = self.use({**self.LEAD, "website": "https://s.com.br"})
        self.instagram_returns(None)
        site = {"whatsapp": "558532229999", "email": "a@s.com.br", "cnpj": "1"}
        with mock.patch.object(enrichment, "visit_website", return_value=site), \
                mock.patch.object(enrichment, "fetch_company",
                                  return_value={"decisor": "Ana (Sócia)", "razao_social": "S LTDA", "email": "x@x.com"}):
            self.execute("instagram", {"leads": [dict(api.rows[0])]})
        row = api.rows[0]
        self.assertEqual((row["telefone"], row["email"], row["decisor"], row["cnpj"]),
                         ("558532229999", "a@s.com.br", "Ana (Sócia)", "1"))

    def test_whatsapp_que_ja_e_de_outro_lead(self):
        api = self.use({**self.LEAD}, {"empresa": "Outra", "telefone": "5585988887777"})
        self.instagram_returns("85988887777")
        task = self.execute("instagram", {"leads": [self.LEAD]})["id"]
        self.assertEqual([r["telefone"] for r in api.rows], ["(85) 3222-0000", "5585988887777"])
        self.assertEqual(api.rows[1]["empresa"], "Outra")
        self.assertEqual(db.get_task(task)["results"][0]["telefone"], "558532220000")

    def test_navegador_fecha_mesmo_com_erro(self):
        self.use()
        scraper = self.instagram_returns("85988887777")
        with mock.patch.object(supa, "save_lead", side_effect=RuntimeError("x")):
            task = self.execute("instagram", {"leads": [self.LEAD]})["id"]
        scraper.return_value.close.assert_called_once()
        self.assertEqual(db.get_task(task)["status"], "pending")

    def test_ia_nao_apaga_dado_conhecido(self):
        api = self.use({"empresa": "A", "telefone": "558532220000", "email": "a@a.com"})
        self.ai_returns([{"empresa": "A", "email": "Não identificado", "reclamacao": "Demora", "dores": ["x"]}])
        sent = {**api.rows[0], "_pontuacao": 50, "reviews": ["2 estrelas: demorou muito"]}
        self.execute("enrich", {"leads": [sent]})
        row = api.rows[0]
        self.assertEqual((row["email"], row["dores"], row["reclamacao"]), ("a@a.com", ["x"], "Demora"))
        self.assertNotIn("_pontuacao", row)


class Tarefas(Base):
    def test_sucesso_limpa_o_erro_da_tentativa_anterior(self):
        self.use()
        self.maps_returns([{"empresa": "A", "telefone": "(85) 99999-0000"}])
        task = db.add_task("scrape", PAYLOAD)
        db.handle_task_failure(task, "falha temporária")
        self.assertIsNone(server.app.test_client().get(f"/api/tasks/{task}").json["error"])
        self.execute("scrape", PAYLOAD, task)
        self.assertEqual((db.get_task(task)["status"], db.get_task(task)["error"]), ("completed", None))

    def test_tarefa_interrompida_volta_para_a_fila(self):
        task = db.add_task("scrape", PAYLOAD)
        db.update_task(task, status="running")
        db.recover_interrupted_tasks()
        self.assertEqual(db.get_task(task)["status"], "pending")


class StatusDoLead(Base):
    def post(self, **body):
        return server.app.test_client().post("/api/leads/status", json=body).status_code

    def test_nome_com_e_comercial_e_lead_inexistente(self):
        api = self.use({"empresa": "Silva & Souza", "telefone": "(85) 3222-0000"},
                       {"empresa": "Sem tel", "telefone": None})
        self.assertEqual(self.post(empresa="Silva & Souza", telefone="558532220000", status="Agendado"), 200)
        self.assertEqual(self.post(empresa="Sem tel", telefone="Não identificado", status="Lixo"), 200)
        self.assertEqual([r["status"] for r in api.rows], ["Agendado", "Lixo"])
        self.assertEqual(self.post(empresa="X", telefone="1", status="Lixo"), 404)
        api.down = True
        self.assertEqual(self.post(empresa="X", telefone="1", status="Lixo"), 500)

    def test_historico_de_contato(self):
        api = self.use({"empresa": "A", "telefone": "558532220000", "status": "Novo"})
        client = server.app.test_client()
        body = {"empresa": "A", "telefone": "558532220000", "status": "Novo", "contatado": True,
                "anotacoes": "Ligar à tarde", "proximo_contato": "2026-12-20"}
        self.assertEqual(client.post("/api/leads/contato", json=body).status_code, 200)
        row = api.rows[0]
        self.assertEqual((row["status"], row["anotacoes"], row["proximo_contato"]),
                         ("Contatado", "Ligar à tarde", "2026-12-20"))
        self.assertTrue(row["ultimo_contato"])
        self.assertEqual(client.post("/api/leads/contato", json={**body, "proximo_contato": "x"}).status_code, 400)
        # Uma nova varredura não mexe no que o usuário escreveu
        self.maps_returns([{"empresa": "A", "telefone": "(85) 3222-0000", "anotacoes": "outra"}])
        self.execute("scrape", PAYLOAD)
        self.assertEqual((row["status"], row["anotacoes"]), ("Contatado", "Ligar à tarde"))


class BancoSemAsColunasNovas(Base):
    """O usuário ainda não rodou sql/001_melhorias.sql."""

    def test_leads_continuam_sendo_salvos(self):
        api = self.use({"empresa": "A", "telefone": "558532220000"}, missing=supa.NEW_COLUMNS)
        self.maps_returns([{"empresa": "A", "telefone": "(85) 3222-0000", "cnpj": "1", "nota_google": "4,0"},
                           {"empresa": "B", "telefone": "(85) 3222-1111", "place_id": "ChIJx"}])
        self.assertEqual(self.execute("scrape", PAYLOAD)["status_message"], "Concluído!")
        self.assertEqual((len(api.rows), api.rows[0]["nota_google"]), (2, "4,0"))
        self.assertNotIn("place_id", api.rows[1])

    def test_historico_avisa_o_que_falta(self):
        self.use(missing=["anotacoes"])
        res = server.app.test_client().post("/api/leads/contato", json={"empresa": "A", "anotacoes": "x"})
        self.assertEqual(res.status_code, 409)
        self.assertIn("pasta sql", res.json["error"])


class BairrosECancelamento(Base):
    @staticmethod
    def lead(n):
        return {"empresa": f"E{n}", "telefone": f"(85) 3222-{n:04d}"}

    def test_divisao_automatica_para_no_volume_da_cidade(self):
        self.use()
        self.maps_returns([self.lead(1), self.lead(2)], [self.lead(3)], [self.lead(4)])
        with mock.patch.object(workers, "list_bairros", return_value=("Centro", "Aldeota", "Meireles")):
            task = self.execute("scrape", {**PAYLOAD, "bairros_auto": True, "volume": 3})
        self.assertEqual(len(task["results"]), 3)
        self.assertEqual([c.kwargs["max_leads"] for c in self.bot.run.call_args_list], [3, 1])

    def test_um_bairro_com_erro_nao_derruba_os_outros(self):
        api = self.use()
        self.maps_returns([self.lead(1)], RuntimeError("timeout"), [self.lead(2)])
        task = self.execute("scrape", {**PAYLOAD, "bairros": "A, B, C"})
        self.assertEqual((task["status"], len(api.rows)), ("completed", 2))
        self.assertIn("1 busca(s) falharam", task["status_message"])

    def test_pagina_mudada_falha_sem_repetir_e_mantem_o_que_salvou(self):
        api = self.use()
        self.maps_returns([self.lead(1)], main.MapsPageError("O Maps mudou"))
        task = self.execute("scrape", {**PAYLOAD, "bairros": "A, B"})
        self.assertEqual((task["status"], task["error"], len(api.rows), len(task["results"])),
                         ("failed", "O Maps mudou", 1, 1))

    def test_cancelar_rodando_mantem_o_que_ja_foi_salvo(self):
        api = self.use()
        task_id = db.add_task("scrape", PAYLOAD)
        self.maps_returns()

        def run(*_, on_scroll, **__):
            if self.bot.run.call_count == 2:
                self.assertTrue(db.cancel_task(task_id))
            on_scroll(1, 2)
            return [self.lead(self.bot.run.call_count)]
        self.bot.run.side_effect = run
        workers.execute({"id": task_id, "type": "scrape", "payload": {**PAYLOAD, "bairros": "A, B, C"}})
        task = db.get_task(task_id)
        self.assertEqual((task["status"], len(task["results"]), len(api.rows)), ("cancelled", 1, 1))
        self.assertFalse(db.cancel_task(task_id))

    def test_cancelar_na_fila(self):
        task_id = db.add_task("scrape", PAYLOAD)
        client = server.app.test_client()
        self.assertEqual(client.post(f"/api/tasks/{task_id}/cancel").status_code, 200)
        self.assertEqual(client.post(f"/api/tasks/{task_id}/cancel").status_code, 409)
        listed = client.get("/api/tasks").json[0]
        self.assertEqual((listed["status"], listed["descricao"]), ("cancelled", "Dentista em Fortaleza"))


if __name__ == "__main__":
    unittest.main()


class VariasCidades(unittest.TestCase):
    """Fila de cidades: cada uma com o seu estado, pausa entre elas e cidades já feitas puladas."""

    def test_cada_cidade_com_seu_estado_e_pula_as_feitas(self):
        payload = {"nicho": "Associação Militar", "volume": 5, "pausa": 0, "pular_feitas": True,
                   "locais": [{"cidade": "Fortaleza", "uf": "CE"}, {"cidade": "Recife", "uf": "PE"},
                              {"cidade": "Salvador", "uf": "BA"}, {"cidade": "Recife", "uf": "PE"}]}
        self.assertEqual(workers._locais(payload), [("Fortaleza", "CE"), ("Recife", "PE"), ("Salvador", "BA")])
        bot = mock.MagicMock(closed=[])
        bot.__enter__.return_value = bot
        bot.run.return_value = []
        with mock.patch.object(workers, "GoogleMapsScraper", return_value=bot), \
             mock.patch.object(workers.supa, "has_leads", side_effect=lambda n, c, uf: c == "Fortaleza"), \
             mock.patch.object(workers.supa, "mark_closed"), mock.patch.object(workers.db, "report_progress"):
            avisos = workers._scrape(1, payload, [])
        buscas = [c.args[0] for c in bot.run.call_args_list]
        self.assertEqual(buscas, ["Associação Militar em Recife PE", "Associação Militar em Salvador BA"])
        self.assertIn("2 de 3 cidades varridas.", avisos)
        self.assertTrue(any("Fortaleza-CE" in a for a in avisos))

    def test_formato_antigo_continua_valendo(self):
        self.assertEqual(workers._locais({"cidade": "Fortaleza, Caucaia", "estado": "ce"}),
                         [("Fortaleza", "CE"), ("Caucaia", "CE")])
