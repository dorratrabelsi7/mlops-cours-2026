"""Filme la démo de secours (docs/demo.webm, environ 3 minutes, sans son, sous-titrée).

Prérequis : make pf-monitoring (Grafana sur :3000) et du trafic récent (monitoring/traffic.py).
uv run --no-project --with playwright python docs/livrables/video.py
"""

import os
import shutil
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
API = "https://scoring-api-617850111056.europe-west1.run.app"
REPO = "https://github.com/dorratrabelsi7/mlops-cours-2026"
GRAFANA = os.getenv("GRAFANA_URL", "http://localhost:3000")
SIZE = {"width": 1280, "height": 720}
CAPTION = """text => { let e = document.getElementById('st-demo');
  if (!e) { e = document.createElement('div'); e.id = 'st-demo'; document.body.append(e);
    e.style.cssText = 'position:fixed;left:0;right:0;bottom:0;z-index:2147483647;' +
      'background:#0f5e59;color:#fff;font:500 25px/1.35 Ubuntu,sans-serif;padding:15px 28px'; }
  e.textContent = text; }"""


def main() -> None:
    with sync_playwright() as p, tempfile.TemporaryDirectory() as tmp:
        browser = p.chromium.launch()
        context = browser.new_context(
            viewport=SIZE, record_video_dir=tmp, record_video_size=SIZE, locale="fr-FR"
        )
        # Session Grafana ouverte avant de filmer : pas d'écran de connexion dans la vidéo
        user, password = os.getenv("GRAFANA_USER", "admin"), os.getenv("GRAFANA_PASSWORD", "admin")
        login = context.request.post(f"{GRAFANA}/login", data={"user": user, "password": password})
        assert login.ok, f"Grafana : {login.status}"
        page = context.new_page()

        def say(text: str, seconds: float) -> None:
            page.evaluate(CAPTION, text)
            page.wait_for_timeout(seconds * 1000)

        def show(url: str, wait: str = "load") -> None:
            page.goto(url, wait_until=wait, timeout=60_000)

        slides = (HERE / "slides.html").as_uri()
        css = "body{zoom:1.058}.s:not(:nth-child(%d)){display:none}"

        show(slides)
        page.add_style_tag(content=css % 1)
        say(
            "Démo du projet : du commit à l'API, puis la surveillance. Décembre 2026.",
            9,
        )
        show(slides)
        page.add_style_tag(content=css % 3)
        say("La chaîne complète. Chaque changement en production passe par Git.", 12)

        show(f"{REPO}/pull/25")
        say("1. Le changement : chaque prédiction reçoit un identifiant (pull request 25).", 11)
        show(f"{REPO}/actions/runs/51770301842")
        say("2. La CI teste le code, construit l'image, la fait prédire, puis la publie.", 12)
        show(f"{REPO}/commit/1821aae")
        say("3. Un commit envoie 10 % du trafic à la nouvelle version (canary).", 12)
        show(f"{REPO}/commit/f4005b9")
        say("4. Les réponses sont identiques : un autre commit passe à 100 %.", 11)

        show(f"{API}/version")
        say(
            "5. La même image tourne en ligne, sur Google Cloud Run : image 2.1.15, modèle v7.",
            10,
        )
        show(f"{API}/docs", "networkidle")
        say("6. Une vraie prédiction, depuis la page publique de l'API.", 5)
        block = page.locator("#operations-default-predict_predict_post")
        block.locator(".opblock-summary").click()
        block.locator(".try-out__btn").click()
        page.wait_for_timeout(2500)
        block.locator("button.execute").scroll_into_view_if_needed()
        page.wait_for_timeout(2500)
        block.locator("button.execute").click()
        answer = block.locator(".live-responses-table")
        answer.wait_for(timeout=40_000)
        answer.scroll_into_view_if_needed()
        say(
            "La réponse : probabilité de défaut, décision (1 = refus) et identifiant de prédiction.",
            14,
        )

        show(f"{GRAFANA}/d/scoring-overview?from=now-15m&to=now&kiosk")
        page.wait_for_timeout(6000)
        say("7. Sur le cluster : trafic, latence, erreurs et taux de refus en direct.", 15)
        show(f"{GRAFANA}/d/scoring-predictions?from=now-30m&to=now&kiosk")
        page.wait_for_timeout(6000)
        say("8. L'extension surveille les réponses du modèle. Ici, le trafic est normal.", 14)

        demo = (HERE.parents[1] / "reports/drift-predictions/dashboard-demo.png").as_uri()
        show(slides)
        page.evaluate(
            """src => { document.body.innerHTML =
            `<img src="${src}" style="display:block;height:640px;margin:0 auto">`; }""",
            demo,
        )
        say(
            "9. Capture du 24 décembre : à 23:55, des montants arrivent multipliés par 10.",
            13,
        )
        say(
            "00:02 — Alerte 1 : les réponses ont changé. Les vrais résultats sont encore inconnus.",
            14,
        )
        say(
            "00:12 — Alerte 2 : les vrais résultats (simulés) confirment, le coût réel a augmenté.",
            13,
        )
        show(slides)
        page.add_style_tag(content=css % 8)
        say("Projet pédagogique : ce modèle ne doit servir à aucune décision réelle.", 9)

        context.close()
        shutil.copy(page.video.path(), HERE.parent / "demo.webm")
        browser.close()


if __name__ == "__main__":
    main()
