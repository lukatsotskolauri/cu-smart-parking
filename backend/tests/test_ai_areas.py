"""The course has 7 AI areas, and every AI feature belongs to exactly one of them."""

import ast
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
APP = ROOT / "backend" / "app"

#: Package in ``app/ai`` -> area.
PACKAGES = {
    "search": "Search",
    "adversarial": "Search",
    "knowledge": "Knowledge",
    "logic": "Knowledge",
    "probability": "Uncertainty",
    "neural": "Neural Networks",
    "csp": "Optimization",
    "ml": "Machine Learning",
    "vision": "Neural Networks",
    "nlp": "NLP",
}
#: The rest of the code of each feature.
FEATURES = {
    "services/spot_search.py": "Search",
    "services/zone_choice.py": "Search",
    "services/rules.py": "Knowledge",
    "services/assignment.py": "Optimization",
    "services/predictions.py": "Uncertainty",
    "services/history.py": "Uncertainty",
    "api/search.py": "Search",
    "api/adversarial.py": "Search",
    "api/rules.py": "Knowledge",
    "api/knowledge.py": "Knowledge",
    "api/csp.py": "Optimization",
    "api/predict.py": "Uncertainty",
    "services/ml_data.py": "Machine Learning",
    "services/ml_store.py": "Machine Learning",
    "services/ml_training.py": "Machine Learning",
    "services/forecast.py": "Machine Learning",
    "services/driver_clusters.py": "Machine Learning",
    "services/neural_forecast.py": "Neural Networks",
    "api/forecast.py": "Machine Learning",
    "api/ml.py": "Machine Learning",
    "services/nlp_booking.py": "NLP",
    "api/nlp.py": "NLP",
    "services/plate_recognition.py": "Neural Networks",
    "services/plate_training.py": "Neural Networks",
    "api/vision.py": "Neural Networks",
}
#: They use the AI modules but are no area themselves: assistant, simulator, admin panel.
NO_AREA = [
    "ai/agent.py",
    "services/agent.py",
    "api/agent.py",
    "api/admin.py",
    "api/sim.py",
    *(p.relative_to(APP).as_posix() for p in sorted((APP / "simulation").glob("*.py"))),
]
MODULES = [
    (path.relative_to(APP).as_posix(), path.relative_to(APP).parts[1])
    for path in sorted((APP / "ai").glob("*/**/*.py"))
]


def areas_of(module: str) -> list[str]:
    tree = ast.parse((APP / module).read_text(encoding="utf-8"))
    return re.findall(r"^AI area: (.+)$", ast.get_docstring(tree) or "", re.MULTILINE)


@pytest.mark.parametrize(("module", "package"), MODULES)
def test_every_ai_module_names_its_area(module, package):
    assert areas_of(module) == [PACKAGES[package]]


@pytest.mark.parametrize(("module", "area"), FEATURES.items())
def test_services_and_endpoints_name_the_area(module, area):
    assert areas_of(module) == [area]


@pytest.mark.parametrize("module", NO_AREA)
def test_what_connects_the_areas_has_none_of_its_own(module):
    assert areas_of(module) == []


@pytest.mark.parametrize("language", ["ka", "en"])
def test_the_ui_knows_the_same_areas(language):
    locale = ROOT / "frontend" / "src" / "locales" / f"{language}.json"
    texts = json.loads(locale.read_text(encoding="utf-8"))["aiAreas"]
    keys = {area.lower().replace(" ", "_") for area in PACKAGES.values()}
    assert len(keys) == 7
    assert set(texts) - {"label"} == keys
    if language == "en":
        assert {texts[key] for key in keys} == set(PACKAGES.values())
