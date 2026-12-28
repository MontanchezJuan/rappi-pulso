"""Orquesta el chat: intenta Gemini, verifica las cifras y, si falla, usa reglas."""

from collections.abc import Callable

from ..config import Settings
from ..core.analytics import Analyzer, Filters
from ..core.ingest import plain
from . import gemini, rules, tools, wording


def _response(text: str, calls: list[dict], mode: str, **extra) -> dict:
    return {
        "respuesta": text, "modo": mode, "modelo": None, "aviso": None,
        "suficiente": bool(calls) and any(c["resultado"]["suficiente"] for c in calls),
        "funciones": [c | {"etiqueta": tools.TOOLS[c["funcion"]].label
                           if c["funcion"] in tools.TOOLS else c["funcion"]} for c in calls],
    } | extra


def answer_with_rules(question: str, a: Analyzer, active: Filters, metric: str,
                      notice: str | None = None) -> dict:
    plan = rules.interpret(question, a, metric)
    if isinstance(plan, str):
        return _response(plan, [], "reglas", aviso=notice)
    name, args = plan
    result = tools.execute(name, args, a, active)
    calls = [{"funcion": name, "argumentos": args, "resultado": result}]
    text = wording.describe(name, result)
    if "por que" in plain(question):
        text += " Los datos muestran qué ocurrió, pero no la causa."
    return _response(text, calls, "reglas", aviso=notice)


def answer(question: str, a: Analyzer, active: Filters, metric: str | None, settings: Settings,
           history: list[dict] | None = None, client_factory: Callable = gemini.make_client) -> dict:
    metric = a.metric(metric).name
    try:
        text, calls, model = gemini.ask(question, history or [], a, active, metric, settings,
                                        client_factory)
    except gemini.GeminiUnavailable as error:
        return answer_with_rules(question, a, active, metric, error.reason)

    bad = wording.unverified_numbers(text, [c["resultado"] for c in calls])
    if not calls and wording.NUMBER.search(text):
        return answer_with_rules(question, a, active, metric,
                                 "Gemini dio una cifra sin consultar los datos y se descartó.")
    if bad:
        # El texto trae un número que Python no calculó: se reemplaza por la redacción segura.
        text = " ".join(wording.describe(c["funcion"], c["resultado"]) for c in calls)
        return _response(text, calls, "gemini", modelo=model,
                         aviso="Se reemplazó el texto de Gemini porque incluía una cifra no verificada.")
    return _response(text, calls, "gemini", modelo=model)
