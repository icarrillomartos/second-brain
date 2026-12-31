"""Regresión de las pruebas de auditoría 03, 03b y 03c con el resultado corregido (C1, C2, C4, C5)."""
import json
import tempfile
import unittest
import uuid
from pathlib import Path

from second_brain.api import Brain
from second_brain.memory import Memory
from second_brain.store import Store, BrainError, now


def bulk_notes(store, specs):
    """Corpus sintético en una transacción; el índice se alimenta igual que con memory.note."""
    writes = []
    for spec in specs:
        payload = {"title": spec["title"], "body": spec["body"], "author": "assistant", "category": "synthesis",
                   "scope": spec["scope"], "provenance": [], "topics": spec.get("topics", []), "aliases": spec.get("aliases", []),
                   "links": spec.get("links", []), "depends_on": [], "status": spec.get("status", "current"),
                   "confidence": "tentative", "valid_from": None, "recorded_at": now()}
        writes.append((spec.get("entity") or "note/" + str(uuid.uuid4()), "note", payload, None))
    return store.batch(writes)


class RetrievalScaleTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="sb-scale-")
        self.store = Store.create(Path(self.temp.name) / "instance")
        self.memory = Memory(self.store)

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def motivation_corpus(self):
        bulk_notes(self.store, [{"title": "Motivación motivación %d" % n, "body": "La motivación %d aparece al actuar en el proyecto %d." % (n, n),
                                 "scope": ["proyecto-%d" % n]} for n in range(650)])
        source = self.memory.capture(title="Reflexión de Iván sobre empezar", author="Iván", role="user", scope=["motivacion"],
                                     text="Cuando empiezo una tarea pequeña, la motivación llega después.")
        target = self.memory.note(title="Empezar genera motivación", body="Empezar una tarea pequeña suele generar la motivación que faltaba al principio.",
                                  author="Iván", category="user_position", scope=["motivacion"], aliases=["arrancar sin ganas"],
                                  provenance=[{"entity": source["entity"], "revision": source["id"], "location": "texto completo", "access": "full"}])
        return source, target

    def test_03_1_scope_applies_before_the_candidate_cap_and_paginates(self):
        """03.1 (C2): con 650 coincidencias ajenas, el ámbito prioritario devuelve primero la nota y la fuente del ámbito."""
        source, target = self.motivation_corpus()
        page = self.memory.search(["motivación"], scope="motivacion")
        self.assertEqual(page["cards"][0]["entity"], target["entity"])
        self.assertEqual(page["cards"][1]["entity"], source["entity"])
        self.assertGreaterEqual(page["total_matches"], 650)
        self.assertEqual(page["next_offset"], len(page["cards"]))
        self.assertTrue(page["more_candidates"])
        second = self.memory.search(["motivación"], scope="motivacion", offset=page["next_offset"])
        first_ids = {c["entity"] for c in page["cards"]}
        self.assertTrue(second["cards"])
        self.assertFalse(first_ids & {c["entity"] for c in second["cards"]})
        self.assertEqual(second["offset"], page["next_offset"])

    def test_03_2_3_precise_title_and_alias_reach_the_target(self):
        """03.2 y 03.3: consulta precisa y alias encuentran la conclusión entre las tres primeras."""
        _, target = self.motivation_corpus()
        by_title = [c["entity"] for c in self.memory.search(["Empezar genera motivación"])["cards"][:3]]
        by_alias = [c["entity"] for c in self.memory.search(["arrancar sin ganas"])["cards"][:3]]
        self.assertIn(target["entity"], by_title)
        self.assertIn(target["entity"], by_alias)

    def test_03_4_superseded_hidden_by_default_visible_with_history(self):
        """03.4: la versión superada queda oculta por defecto y visible con include_history."""
        source, _ = self.motivation_corpus()
        old = self.memory.note(title="Versión antigua: motivación por fuerza de voluntad", body="La motivación nace de la fuerza de voluntad.",
                               author="assistant", category="synthesis", scope=["motivacion"], status="superseded",
                               provenance=[{"entity": source["entity"], "revision": source["id"], "location": "texto", "access": "full"}])
        hidden = [c["entity"] for c in self.memory.search(["fuerza de voluntad"])["cards"]]
        shown = [c["entity"] for c in self.memory.search(["fuerza de voluntad"], include_history=True)["cards"]]
        self.assertNotIn(old["entity"], hidden)
        self.assertIn(old["entity"], shown)

    def test_03_5_current_synthesis_precedes_long_original_and_kinds_filter(self):
        """03.5 (C5): síntesis vigentes primero, originales a demanda con kinds."""
        original = self.memory.capture(title="Original largo", author="Autora ajena", role="external", scope=["motivacion"],
                                       text=("motivación " * 40 + "\n") * 30)
        synthesis = self.memory.note(title="Síntesis vigente sobre motivación", body="La motivación aparece al actuar.", author="assistant",
                                     category="synthesis", scope=["motivacion"],
                                     provenance=[{"entity": original["entity"], "revision": original["id"], "location": "texto", "access": "full"}])
        default = self.memory.search(["motivación"])
        self.assertEqual([c["kind"] for c in default["cards"]], ["note", "source"])
        self.assertEqual(default["cards"][0]["entity"], synthesis["entity"])
        only_sources = self.memory.search(["motivación"], kinds=["source"])
        self.assertEqual([c["entity"] for c in only_sources["cards"]], [original["entity"]])
        self.assertEqual(only_sources["total_matches"], 1)
        with self.assertRaisesRegex(BrainError, "kinds"):
            self.memory.search(["motivación"], kinds=["pdf"])
        with self.assertRaises(BrainError):
            self.memory.search(["motivación"], offset=-1)
        with self.assertRaises(BrainError):
            self.memory.search(["motivación"], max_candidates=0)

    def test_03_6_neighbors_paginate_sixty_links_without_loss(self):
        """03.6 (C4): 60 relaciones se recorren completas con offset; antes se perdían 10."""
        targets = bulk_notes(self.store, [{"title": "Destino %d" % n, "body": "Nodo %d." % n, "scope": ["red"]} for n in range(60)])
        links = [{"entity": t["entity"], "relation": "related", "reason": "Prueba de paginación %d" % n} for n, t in enumerate(targets)]
        hub = bulk_notes(self.store, [{"title": "Nodo central", "body": "Enlaza sesenta notas.", "scope": ["red"], "links": links}])[0]
        first = self.memory.neighbors(hub["entity"], limit=50)
        self.assertEqual((len(first["links"]), first["total"], first["next_offset"], first["more"]), (50, 60, 50, True))
        rest = self.memory.neighbors(hub["entity"], limit=50, offset=first["next_offset"])
        self.assertEqual((len(rest["links"]), rest["next_offset"], rest["more"]), (10, None, False))
        seen = [l["entity"] for l in first["links"] + rest["links"]]
        self.assertEqual(len(seen), len(set(seen)))
        self.assertEqual(set(seen), {t["entity"] for t in targets})
        with self.assertRaises(BrainError):
            self.memory.neighbors(hub["entity"], limit=51)

    def test_03_7_map_paginates_and_filters_by_scope(self):
        """03.7 (C4): el mapa de 151 temas se pagina y se acota por ámbito."""
        bulk_notes(self.store, [{"title": "Tema %d" % n, "body": "Contenido %d." % n, "topics": ["tema-%03d" % n],
                                 "scope": ["ambito-a" if n < 10 else "ambito-b"]} for n in range(151)])
        first = self.memory.map(limit=100)
        self.assertEqual((len(first["topics"]), first["total"], first["next_offset"]), (100, 151, 100))
        rest = self.memory.map(limit=100, offset=100)
        self.assertEqual((len(rest["topics"]), rest["next_offset"], rest["more"]), (51, None, False))
        self.assertEqual(set(first["topics"]) | set(rest["topics"]), {"tema-%03d" % n for n in range(151)})
        scoped = self.memory.map(scope="ambito-a")
        self.assertEqual(scoped["total"], 10)
        self.assertTrue(all(t < "tema-010" for t in scoped["topics"]))
        with self.assertRaises(BrainError):
            self.memory.map(limit=201)

    def web_corpus(self, distractor_scopes=20, distractors=500):
        webs = ("hardment-web", "minijuego-web", "pagina-venta-libro")
        helpers = bulk_notes(self.store, [
            {"title": "Preferencia aprendida: primero en local", "body": "Para cualquier página web nueva, publicar primero en local y después en el proveedor.", "scope": ["preferencias"]},
            {"title": "Corrección de Iván: sin fondos oscuros", "body": "Corrección sobre el diseño web: sin fondos oscuros en ninguna página.", "scope": ["preferencias"]}])
        criteria = []
        for web in webs:
            for i in range(10):
                criteria.append({"title": "%s: criterio visual %d" % (web, i), "scope": ["encargo:" + web], "topics": ["diseno", "web", web],
                                 "body": "Criterios visuales de la página web %s: diseño %d aprobado, tipografía y espaciado." % (web, i),
                                 "links": [{"entity": helpers[0]["entity"], "relation": "applies", "reason": "Preferencia que rige este criterio"},
                                           {"entity": helpers[1]["entity"], "relation": "applies", "reason": "Corrección vigente"}]})
        bulk_notes(self.store, criteria)
        bulk_notes(self.store, [{"title": "Nota ajena %d" % n, "body": "Un diseño web con criterios distintos para otro proyecto %d." % n,
                                 "scope": ["proyecto:otro-%d" % (n % distractor_scopes)], "topics": ["otro-%d" % (n % 123)]} for n in range(distractors)])
        return webs, helpers

    def test_03b_orient_computes_focuses_from_the_query_and_begin_drops_the_global_map(self):
        """03b.1 y 03b.2 (C1): focos por consulta en lugar de mapa global; expandir un foco lista sus notas."""
        webs, _ = self.web_corpus(distractor_scopes=20, distractors=120)
        query = "página web nueva diseño criterios visuales"
        orient = self.memory.orient([query])
        groups = {g["group"]: g for g in orient["groups"]}
        self.assertEqual(len(orient["groups"]), 8)
        for web in webs:
            self.assertIn("scope:encargo:" + web, groups)
            self.assertEqual(groups["scope:encargo:" + web]["count"], 10)
            self.assertEqual(len(groups["scope:encargo:" + web]["examples"]), 3)
        self.assertGreater(orient["total_groups"], 8)
        self.assertEqual(orient["next_offset"], 8)
        self.assertLessEqual(orient["chars"], 4000)
        focus = self.memory.search([query], scope="encargo:pagina-venta-libro", limit=20)
        titles = [c["title"] for c in focus["cards"][:10]]
        self.assertEqual(sorted(titles), sorted("pagina-venta-libro: criterio visual %d" % i for i in range(10)))
        self.store.close()
        brain = Brain(Path(self.temp.name) / "instance")
        try:
            begin = brain.call("context", "begin", {"query": query})
            self.assertIn("orient", begin)
            self.assertNotIn("map", begin)
            self.assertIn("conflicts", begin)
            self.assertLess(len(json.dumps(begin, ensure_ascii=False)), 8000)
            self.assertIn("map", brain.call("context", "begin", {}))
            with self.assertRaises(BrainError):
                brain.call("memory", "orient", {"queries": [query], "limit": 0})
        finally:
            brain.store.close()
        self.store = Store(Path(self.temp.name) / "instance")

    def test_03c_same_corpus_same_query_precision_and_cost(self):
        """03c (C1, C2): 532 notas, consulta realista; focos, precisión 12/12, recorrido completo y coste acotado."""
        webs, helpers = self.web_corpus()
        query = "página web nueva criterios visuales diseño"
        calls = 0
        orient = self.memory.orient([query]); calls += 1
        top = [g["group"] for g in orient["groups"]]
        for web in webs:
            self.assertIn("scope:encargo:" + web, top)
        self.assertLessEqual(orient["chars"], 4000)
        self.assertEqual(orient["matches"], 532)
        page = self.memory.search([query], scope="encargo:hardment-web", limit=12); calls += 1
        relevant = {c["entity"] for c in page["cards"] if c["title"].split(":")[0] in webs or c["entity"] in {h["entity"] for h in helpers}}
        self.assertEqual(len(page["cards"]), 12)
        self.assertEqual(len(relevant), 12, "precisión 12/12")
        self.assertEqual(page["total_matches"], 532)
        self.assertTrue(all(c["scope"] == ["encargo:hardment-web"] for c in page["cards"][:10]))
        reached = set()
        for card in page["cards"][:3]:
            reached |= {l["entity"] for l in self.memory.neighbors(card["entity"])["links"]}; calls += 1
        self.assertTrue({h["entity"] for h in helpers} <= reached)
        self.assertLessEqual(calls, 5)
        seen, offset = set(), 0
        while offset is not None:
            batch = self.memory.search([query], limit=100, budget_chars=32000, offset=offset, max_candidates=5000)
            seen |= {c["entity"] for c in batch["cards"]}
            offset = batch["next_offset"]
        self.assertEqual(len(seen), 532)
        print("\n03c medido: orient_chars=%d candidatos_pagina=%d total=%d precision=%d/12 llamadas=%d" % (orient["chars"], page["candidates"], page["total_matches"], len(relevant), calls))

    def test_budget_smaller_than_one_card_still_advances(self):
        """Revisión D1 (C2): con un presupuesto menor que una tarjeta se devuelve al menos una y next_offset avanza."""
        bulk_notes(self.store, [{"title": "Nota con título largo sobre motivación " + "x" * 300, "body": "motivación", "scope": ["ambito-" + "y" * 200]} for _ in range(3)])
        page = self.memory.search(["motivación"], budget_chars=256)
        self.assertEqual(len(page["cards"]), 1)
        self.assertTrue(page["over_budget"])
        self.assertEqual(page["next_offset"], 1)
        second = self.memory.search(["motivación"], budget_chars=256, offset=page["next_offset"])
        self.assertNotEqual(second["cards"][0]["entity"], page["cards"][0]["entity"])
        self.assertEqual(self.memory.search(["motivación"], budget_chars=256, offset=2)["next_offset"], None)

    def test_orient_declares_truncation_and_validates_arguments(self):
        """Revisión D5 (C1): orient avisa cuando agrupa solo las mejores coincidencias; argumentos fuera de rango se rechazan."""
        bulk_notes(self.store, [{"title": "Motivación %d" % n, "body": "motivación", "scope": ["ambito-%d" % (n % 4)]} for n in range(20)])
        cut = self.memory.orient(["motivación"], max_matches=10)
        self.assertTrue(cut["truncated"])
        self.assertEqual(cut["matches"], 10)
        self.assertIn("mínimos", cut["note"])
        self.assertEqual(sum(g["count"] for g in cut["groups"]), 10)
        full = self.memory.orient(["motivación"])
        self.assertFalse(full["truncated"])
        self.assertEqual(sum(g["count"] for g in full["groups"]), 20)
        for bad in (dict(offset=-1), dict(limit=51), dict(max_matches=0), dict(scope=[17])):
            with self.assertRaises(BrainError):
                self.memory.orient(["motivación"], **bad)
        # 5.4 accepts a single scope and its list form with identical semantics.
        self.assertEqual(self.memory.orient(["motivación"], scope="ambito-1")["matches"],
                         self.memory.orient(["motivación"], scope=["ambito-1"])["matches"])
        self.assertEqual(self.memory.map(scope="ambito-1")["topics"],
                         self.memory.map(scope=["ambito-1"])["topics"])
        self.assertEqual([x["entity"] for x in self.memory.search(["motivación"], scope="ambito-1")["cards"]],
                         [x["entity"] for x in self.memory.search(["motivación"], scope=["ambito-1"])["cards"]])

    def test_index_rebuilds_for_instances_created_before_this_version(self):
        """Puerta de índice: una instancia anterior reconstruye cards, scopes y cites al abrirse."""
        source, target = self.motivation_corpus()
        self.store.local("index_version", 2)
        self.store.close()
        self.store = Store(Path(self.temp.name) / "instance")
        self.memory = Memory(self.store)
        self.assertEqual(self.store.local("index_version"), 3)
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM cards").fetchone()[0], 652)
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM scopes WHERE scope='motivacion'").fetchone()[0], 2)
        self.assertEqual(self.store.db.execute("SELECT note FROM cites WHERE source=?", (source["entity"],)).fetchone()[0], target["entity"])
        self.assertEqual(self.memory.search(["motivación"], scope="motivacion")["cards"][0]["entity"], target["entity"])


if __name__ == "__main__":
    unittest.main()
