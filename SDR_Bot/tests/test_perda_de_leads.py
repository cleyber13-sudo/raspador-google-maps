"""Testes dos bugs que apagavam ou perdiam leads. Sem rede: o Supabase é simulado.

Rodar, na pasta SDR_Bot:  python -m unittest discover tests
"""

import os
import re
import sys
import tempfile
import types
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlsplit

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# main e social_scraper abrem o Chrome: aqui entram substitutos
for _name, _cls in (("main", "GoogleMapsScraper"), ("social_scraper", "SocialScraper")):
    _module = types.ModuleType(_name)
    setattr(_module, _cls, mock.MagicMock())
    sys.modules[_name] = _module

_cwd = os.getcwd()
os.chdir(tempfile.mkdtemp())  # o banco de tarefas usa caminho relativo
import database as db  # noqa: E402
os.chdir(_cwd)
import enrichment  # noqa: E402
import server  # noqa: E402
import supabase_client as supa  # noqa: E402
import workers  # noqa: E402
from utils import format_phone, is_mobile_brazil, normalize_lead, phone_variants  # noqa: E402

PAYLOAD = {"nicho": "Dentista", "cidade": "Fortaleza", "estado": "CE"}


class FakeSupabase:
    """Imita o PostgREST no que o sistema usa, com UNIQUE em telefone."""

    def __init__(self, *rows):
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
        filters = {k: v for k, v in query.items() if k not in ("select", "on_conflict")}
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
    def use(self, *rows):
        self.api = FakeSupabase(*rows)
        for p in (
            mock.patch.object(supa, "SUPABASE_URL", "http://supabase.test"),
            mock.patch.object(supa, "SUPABASE_KEY", "chave"),
            mock.patch.object(supa.requests, "request", self.api.request),
            mock.patch("time.sleep"),
            mock.patch("builtins.print"),
            mock.patch.object(enrichment, "_try_discover_instagram_from_website"),
            mock.patch.object(enrichment, "_try_discover_instagram_from_google"),
        ):
            p.start()
            self.addCleanup(p.stop)
        return self.api

    def maps_returns(self, value):
        bot = mock.MagicMock()
        bot.return_value.run.side_effect = value if isinstance(value, Exception) else [value]
        p = mock.patch.object(workers, "GoogleMapsScraper", bot)
        p.start()
        self.addCleanup(p.stop)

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
                workers.run_scraper_task(db.add_task("scrape", PAYLOAD), PAYLOAD, {})
                self.assertEqual(len(api.rows), 1)
                row = api.rows[0]
                self.assertEqual((row["status"], row["decisor"], row["email"], row["dores"]),
                                 ("Agendado", "Ana", "a@a.com", ["x"]))
                self.assertEqual(row["nota_google"], "4,9")

    def test_lead_novo_entra_completo(self):
        api = self.use()
        self.maps_returns([{"empresa": "A", "telefone": "(85) 99999-0000"}, {"empresa": "Sem tel"}])
        workers.run_scraper_task(db.add_task("scrape", PAYLOAD), PAYLOAD, {})
        self.assertEqual([(r["telefone"], r["status"]) for r in api.rows], [("5585999990000", "Novo")])

    def test_avisa_quando_o_banco_nao_salva(self):
        self.use().down = True
        self.maps_returns([{"empresa": "A", "telefone": "(85) 99999-0000"}])
        task = db.add_task("scrape", PAYLOAD)
        workers.run_scraper_task(task, PAYLOAD, {})
        self.assertIn("1 lead(s) não foram salvos", db.get_task(task)["status_message"])


class FluxoCompleto(Base):
    def test_falha_do_maps_vai_para_nova_tentativa(self):
        self.use()
        self.maps_returns(RuntimeError("maps caiu"))
        task = db.add_task("fullflow", PAYLOAD)
        workers.run_fullflow_task(task, PAYLOAD, {})
        self.assertEqual(db.get_task(task)["status"], "pending")
        for _ in range(3):
            self.maps_returns(RuntimeError("maps caiu"))
            workers.run_fullflow_task(task, PAYLOAD, {})
        self.assertEqual(db.get_task(task)["status"], "failed")

    def test_whatsapp_novo_atualiza_sem_duplicar_e_sem_perder_leads(self):
        api = self.use()
        self.maps_returns([
            {"empresa": "Silva & Souza", "telefone": "(85) 3222-0000", "instagram": "https://instagram.com/s"},
            {"empresa": "B", "telefone": "(85) 3222-1111"},
        ])
        scraper = self.instagram_returns("5585988887777")
        self.ai_returns([{"empresa": "silva & souza", "decisor": "Ana", "dores": ["x"],
                          "email": "Não identificado"}])
        statuses = []
        original = db.update_task
        with mock.patch.object(db, "update_task",
                               side_effect=lambda *a, **k: (statuses.append(k.get("status")), original(*a, **k))):
            task = db.add_task("fullflow", PAYLOAD)
            workers.run_fullflow_task(task, PAYLOAD, {})
        result = db.get_task(task)
        self.assertEqual(len(api.rows), 2)
        self.assertEqual((api.rows[0]["telefone"], api.rows[0]["decisor"], api.rows[0]["tipo_tel"]),
                         ("5585988887777", "Ana", "Celular"))
        self.assertEqual(len(result["results"]), 2)  # o lead sem resposta da IA continua na lista
        self.assertIn("1 lead(s) ficaram sem resposta", result["status_message"])
        self.assertEqual(statuses.count("completed"), 1)  # não "conclui" entre as fases
        scraper.return_value.close.assert_called_once()


class InstagramEIA(Base):
    LEAD = {"empresa": "Silva & Souza", "telefone": "(85) 3222-0000", "instagram": "https://instagram.com/s"}

    def test_busca_avulsa_grava_o_whatsapp_e_informa_o_telefone_anterior(self):
        api = self.use({**self.LEAD, "status": "Contatado"})
        self.instagram_returns("85988887777")
        task = db.add_task("instagram", {})
        enrichment.discover_instagram(task, {"leads": [{**self.LEAD, "status": "Novo"}]})
        self.assertEqual([(r["telefone"], r["status"]) for r in api.rows], [("5585988887777", "Contatado")])
        self.assertNotIn("_telefone_anterior", api.rows[0])
        self.assertEqual(db.get_task(task)["results"][0]["_telefone_anterior"], "(85) 3222-0000")

    def test_whatsapp_que_ja_e_de_outro_lead(self):
        api = self.use({**self.LEAD}, {"empresa": "Outra", "telefone": "5585988887777"})
        self.instagram_returns("85988887777")
        task = db.add_task("instagram", {})
        enrichment.discover_instagram(task, {"leads": [self.LEAD]})
        self.assertEqual([r["telefone"] for r in api.rows], ["(85) 3222-0000", "5585988887777"])
        self.assertEqual(api.rows[1]["empresa"], "Outra")
        self.assertEqual(db.get_task(task)["results"][0]["telefone"], "558532220000")

    def test_navegador_fecha_mesmo_com_erro(self):
        self.use()
        scraper = self.instagram_returns("85988887777")
        task = db.add_task("instagram", {})
        with mock.patch.object(supa, "save_lead", side_effect=RuntimeError("x")):
            enrichment.discover_instagram(task, {"leads": [self.LEAD]})
        scraper.return_value.close.assert_called_once()
        self.assertEqual(db.get_task(task)["status"], "pending")

    def test_ia_nao_apaga_dado_conhecido(self):
        api = self.use({"empresa": "A", "telefone": "558532220000", "email": "a@a.com"})
        self.ai_returns([{"empresa": "A", "email": "Não identificado", "decisor": "Ana", "dores": ["x"]}])
        enrichment.enrich_leads(db.add_task("enrich", {}), {"leads": [dict(api.rows[0])]})
        self.assertEqual((api.rows[0]["email"], api.rows[0]["decisor"]), ("a@a.com", "Ana"))


class Tarefas(Base):
    def test_sucesso_limpa_o_erro_da_tentativa_anterior(self):
        self.use()
        self.maps_returns([{"empresa": "A", "telefone": "(85) 99999-0000"}])
        task = db.add_task("scrape", PAYLOAD)
        db.handle_task_failure(task, "falha temporária")
        self.assertIsNone(server.app.test_client().get("/api/status").json["error"])
        workers.run_scraper_task(task, PAYLOAD, {})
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


if __name__ == "__main__":
    unittest.main()
