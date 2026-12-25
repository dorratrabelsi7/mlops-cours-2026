"""Dessine le schéma d'architecture commun au rapport et au poster (architecture.svg)."""

from pathlib import Path

INK, LINE, TEAL, PALE, HOT, WARM = "#14302f", "#5b7472", "#0f5e59", "#e6f0ee", "#c2410c", "#fdeee4"
W, H, GX, GY = 218, 88, 262, 130
BOXES = {  # nom : (colonne, ligne, titre, détail, famille)
    "data": (0, 0, "Données", "DVC + S3", "n"),
    "pipe": (1, 0, "Pipeline", "Kubeflow, 3 gates", "n"),
    "reg": (2, 0, "Registre", "MLflow @champion", "n"),
    "ci": (3, 0, "Tests et image", "GitHub Actions", "n"),
    "ct": (0, 1, "Ré-entraînement", "webhook + gate", "n"),
    "api": (1, 1, "API de scoring", "KServe, canary", "key"),
    "cd": (2, 1, "Déploiement", "Git + Argo CD", "n"),
    "img": (3, 1, "Image publiée", "GHCR", "n"),
    "alert": (0, 2, "Alertes", "Alertmanager", "ext"),
    "mon": (1, 2, "Surveillance", "Prometheus, Evidently", "ext"),
    "truth": (2, 2, "Vrais résultats", "reçus en retard", "ext"),
    "cloud": (3, 2, "API en ligne", "Google Cloud Run", "key"),
}
ARROWS = [("data", "pipe"), ("pipe", "reg"), ("reg", "ci"), ("ci", "img"), ("img", "cd"),
          ("cd", "api"), ("img", "cloud"), ("api", "mon"), ("truth", "mon"), ("mon", "alert"),
          ("alert", "ct"), ("ct", "data")]  # fmt: skip
FILL = {"n": (PALE, TEAL, INK), "key": (TEAL, TEAL, "#ffffff"), "ext": (WARM, HOT, INK)}


def main() -> None:
    width, height = 3 * GX + W + 8, 2 * GY + H + 8
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        'font-family="Ubuntu, sans-serif" role="img" aria-label="Architecture de bout en bout">',
        '<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
        f'markerHeight="7" orient="auto"><path d="M0 0 10 5 0 10z" fill="{LINE}"/></marker></defs>',
    ]
    pos = {k: (4 + c * GX, 4 + r * GY) for k, (c, r, *_) in BOXES.items()}
    for src, dst in ARROWS:
        (x1, y1), (x2, y2) = pos[src], pos[dst]
        if y1 == y2:
            right = x2 > x1
            line = (x1 + W + 3 if right else x1 - 3, y1 + H / 2, x2 - 3 if right else x2 + W + 3)
            coords = f'x1="{line[0]}" y1="{line[1]}" x2="{line[2]}" y2="{line[1]}"'
        else:
            down = y2 > y1
            coords = (
                f'x1="{x1 + W / 2}" y1="{y1 + H + 3 if down else y1 - 3}" '
                f'x2="{x2 + W / 2}" y2="{y2 - 3 if down else y2 + H + 3}"'
            )
        out.append(f'<line {coords} stroke="{LINE}" stroke-width="3" marker-end="url(#a)"/>')
    for key, (_, _, title, detail, kind) in BOXES.items():
        x, y = pos[key]
        fill, stroke, text = FILL[kind]
        out.append(
            f'<rect x="{x}" y="{y}" width="{W}" height="{H}" rx="6" fill="{fill}" '
            f'stroke="{stroke}" stroke-width="2"/>'
            f'<text x="{x + W / 2}" y="{y + 41}" text-anchor="middle" font-size="23" '
            f'font-weight="700" fill="{text}">{title}</text>'
            f'<text x="{x + W / 2}" y="{y + 69}" text-anchor="middle" font-size="18" '
            f'fill="{text}">{detail}</text>'
        )
    out.append("</svg>\n")
    Path(__file__).with_name("architecture.svg").write_text("\n".join(out), encoding="utf-8")


if __name__ == "__main__":
    main()
