"""The YAML exported by "Mis búsquedas" loads with ``load_config`` and matches
the same processes as the page (SPEC section 6). Skipped without Node."""

from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from conftest import FIXTURES_DIR, REPO_ROOT
from secop.config import load_config
from secop.export import build_config_payload
from secop.matching import match_process

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node is not installed")

DEFINITIONS = [
    {"name": "Vías: «norte» # 1", "include": ["construccion*", "vía férrea"]},
    {"name": '"Comillas" y \\ barra', "include": ['tubería 2"', "it's", "obra: norte", "# numeral", "- guion", "*comodín*".strip("*") + "*"]},
    {"name": "true", "include": ["yes", "null", "1e3", "2026-01-01", "papelería"], "exclude": ["{oficina}: x", "[lista]"]},
    {"name": "🌊 Ñandú\u2028fin", "include": ["planta*", "🚧 obra", "mejoramiento"], "ignore_phrases": ["planta de tratamiento"]},
    {"name": "Sinónimos", "include": ["interventoria"], "synonyms": [["interventoría", "seguimiento: técnico", "supervisi*"], ["a, b", "c#d"]]},
    {"name": "Sin sinónimos", "include": ["acueducto"], "use_synonyms": False},
    {"name": "hydrology", "include": ["sistema de abastecimiento de agua"], "exclude": ["suministro"]},
]


@pytest.fixture(scope="module")
def exported(config, columns):
    cases = json.loads((FIXTURES_DIR / "free_text_cases.json").read_text(encoding="utf-8"))
    texts = [(p["title"], p["description"]) for p in cases["processes"]]
    texts += [('Tubería 2" para obra: norte', "It's a test # numeral"), ("2026-01-01 yes", "comodines - guion c#d"),
              ("Seguimiento: técnico", "🚧 obra"), ("Vía férrea", "Papelería {oficina}: x"), ("Acueducto", "Supervisión")]
    payload = json.dumps({"config": build_config_payload(config, columns, None), "definitions": DEFINITIONS, "texts": texts})
    run = subprocess.run([NODE, str(REPO_ROOT / "tests" / "js" / "export_yaml.mjs")], input=payload.encode("utf-8"),
                         check=True, capture_output=True)
    return texts, json.loads(run.stdout.decode("utf-8"))


@pytest.mark.parametrize("index", range(len(DEFINITIONS)), ids=[f"definition-{i}" for i in range(len(DEFINITIONS))])
def test_exported_yaml_loads_and_gives_the_same_results(tmp_path, config, exported, index) -> None:
    texts, results = exported
    result = results[index]
    path = tmp_path / "searches.yml"
    path.write_text(result["yaml"], encoding="utf-8")
    loaded = load_config(path)
    assert len(loaded.searches) == 1
    search = loaded.searches[0]
    assert search.name == result["name"]
    assert search.id not in {s.id for s in config.searches}
    assert loaded.published_since == config.published_since
    labels = [[label for m in match_process([search], *text) for label in m.labels] for text in texts]
    assert labels == result["labels"]
    assert any(labels), "the case must match something"
