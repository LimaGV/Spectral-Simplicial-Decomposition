"""Publish geometric diagnostics/figures from stored validation cases only."""
# ruff: noqa: E402

import json
from itertools import combinations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Patch
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
import numpy as np
from scipy.spatial import ConvexHull

from dse.coverage_decision import polygon_vertices, maf8_local_union
from dse.environment import ROOT
from dse.maf import MaF

REPORT = ROOT / "reports/validation/maximum_geometric_coverage"
NAMES = ("dtlz1", "dtlz2", "dtlz5", "wfg3", "wfg4", "maf8", "maf9", "maf13")


def load(name, policy):
    return json.loads((REPORT / "cases" / f"{name}-{policy}.json").read_text(encoding="utf-8"))


def geometry(name):
    with np.load(REPORT / "geometry" / f"{name}.npz", allow_pickle=False) as data:
        arrays = {k: data[k].copy() for k in data.files}
    cells = [arrays["cells"][a:b] for a, b in zip(arrays["offsets"][:-1], arrays["offsets"][1:])]
    return arrays["points"], cells, arrays


def save(fig, name):
    folder = REPORT / "figures"
    folder.mkdir(exist_ok=True)
    fig.tight_layout()
    fig.savefig(folder / f"{name}.png", dpi=180)
    plt.close(fig)


def annotate(ax, points):
    done = set()
    for i, p in enumerate(points):
        if i in done:
            continue
        ids = [j for j, q in enumerate(points) if np.linalg.norm(p - q) < 1e-9]
        done.update(ids)
        label = ",".join(f"f{j + 1}" for j in ids)
        ax.annotate(label, p, xytext=(4, 5), textcoords="offset points", fontsize=8)


def plane_regions(ax, cells, metrics):
    covered = set(metrics["covered_cell_indices"])
    overlap = set(metrics["overlap_cell_indices"])
    for i, p in enumerate(cells):
        p = p[ConvexHull(p).vertices]
        color = "#e69f00" if i in overlap else "#4daf4a" if i in covered else "#e57373"
        ax.add_patch(Polygon(p, color=color, alpha=0.65, linewidth=0))


def spectral_2d(name):
    points, cells, _ = geometry(name)
    fig, axes = plt.subplots(2, 2, figsize=(12, 10))
    hull = points[ConvexHull(points).vertices]
    hull = np.vstack((hull, hull[0]))
    for column, policy in enumerate(("A", "B")):
        r = load(name, policy)
        for ax in axes[:, column]:
            ax.plot(*hull.T, color="black", linewidth=1)
            ax.scatter(*points.T, color="black", s=15)
            annotate(ax, points)
            ax.set(
                xlim=(points[:, 0].min() - 0.6, points[:, 0].max() + 0.6),
                ylim=(points[:, 1].min() - 0.6, points[:, 1].max() + 0.6),
                xlabel="Coordenada espectral 1",
                ylabel="Coordenada espectral 2",
            )
            ax.set_aspect("equal")
        for i, g in enumerate(r["groups"]):
            p = points[g]
            axes[0, column].add_patch(
                Polygon(p, edgecolor=f"C{i % 10}", facecolor=f"C{i % 10}", alpha=0.2)
            )
        plane_regions(axes[1, column], cells, r)
        axes[0, column].set_title(
            f"{policy}: {len(r['groups'])} triângulos · C={100 * r['coverage']:.4f}%"
        )
        axes[1, column].set_title(f"União · sobreposição máxima={r['maximum_overlap']:.6g}")
    fig.legend(
        handles=[
            Patch(color="#4daf4a", label="Coberta uma vez"),
            Patch(color="#e69f00", label="Interseção múltipla"),
            Patch(color="#e57373", label="Não coberta"),
        ],
        loc="lower center",
        ncol=3,
    )
    fig.suptitle(f"{name.upper()} · espaço espectral congelado; mesma escala A/B", fontsize=14)
    fig.subplots_adjust(bottom=0.08, top=0.92)
    save(fig, f"spectral_{name}")


def spectral_1d(name):
    points, _, _ = geometry(name)
    fig, axes = plt.subplots(1, 2, figsize=(13, 5), sharex=True, sharey=True)
    for ax, policy in zip(axes, ("A", "B"), strict=True):
        r = load(name, policy)
        for i, g in enumerate(r["groups"]):
            p = points[g, 0]
            ax.plot(p, [i, i], "o-", color=f"C{i % 10}")
            ax.text(
                p.mean(),
                i + 0.12,
                f"G{i + 1}: f{g[0] + 1},f{g[1] + 1}; L={abs(p[1] - p[0]):.5f}",
                fontsize=8,
                ha="center",
            )
        ax.set(title=f"{policy} · cobertura 100% · sobreposição 1", xlabel="Coordenada espectral")
        ax.set_yticks([])
    fig.suptitle(
        f"{name.upper()} · sete segmentos geometricamente coincidentes; separação vertical só identifica rótulos"
    )
    save(fig, f"spectral_{name}")


def collection3d(ax, points, color, alpha):
    faces = points[ConvexHull(points).simplices]
    ax.add_collection3d(
        Poly3DCollection(faces, facecolors=color, edgecolors=color, alpha=alpha, linewidths=0.4)
    )


def spectral_maf8():
    points, cells, _ = geometry("maf8")
    b = load("maf8", "B")
    families = [
        ("A", load("maf8", "A")["groups"], load("maf8", "A")["coverage"]),
        ("B", b["groups"], b["coverage"]),
        (
            "Exemplo diagnóstico",
            b["diagnostic_example"]["groups"],
            b["diagnostic_example"]["spectral"]["coverage"],
        ),
    ]
    fig = plt.figure(figsize=(18, 6))
    for k, (name, groups, coverage) in enumerate(families, 1):
        ax = fig.add_subplot(1, 3, k, projection="3d")
        hull = ConvexHull(points)
        for i, j in set(tuple(sorted(e)) for face in hull.simplices for e in combinations(face, 2)):
            ax.plot(*points[[i, j]].T, color="gray", alpha=0.35, linewidth=0.7)
        for i, g in enumerate(groups):
            collection3d(ax, points[g], f"C{i % 10}", 0.22)
        ax.scatter(*points.T, color="black", s=14)
        for i, p in enumerate(points):
            ax.text(*p, f" f{i + 1}", fontsize=8)
        ax.set(
            xlim=(-3, 3),
            ylim=(-3, 3),
            zlim=(-0.8, 0.8),
            xlabel="Espectral 1",
            ylabel="Espectral 2",
            zlabel="Espectral 3",
            title=f"{name}: {len(groups)} tetraedros · C={100 * coverage:.4f}%",
        )
        ax.view_init(elev=25, azim=-65)
        ax.set_box_aspect((6, 6, 1.6))
    fig.suptitle(
        "MaF8 · fecho convexo e tetraedros no espaço espectral 3D; mesma escala/perspectiva"
    )
    save(fig, "spectral_maf8")
    fig = plt.figure(figsize=(13, 6))
    for column, policy in enumerate(("A", "B"), 1):
        r = load("maf8", policy)
        ax = fig.add_subplot(1, 2, column, projection="3d")
        missing = set(r["uncovered_cell_indices"])
        for i, cell in enumerate(cells):
            collection3d(ax, cell, "#d95f5f" if i in missing else "#4daf4a", 0.035)
        ax.set(
            xlim=(-3, 3),
            ylim=(-3, 3),
            zlim=(-0.8, 0.8),
            xlabel="Espectral 1",
            ylabel="Espectral 2",
            zlabel="Espectral 3",
            title=f"{policy}: não coberta={100 * (1 - r['coverage']):.4f}%",
        )
        ax.view_init(elev=25, azim=-65)
        ax.set_box_aspect((6, 6, 1.6))
    fig.suptitle(
        "MaF8 · células disjuntas: verde coberta, vermelho não coberta (volume, não projeção 2D)"
    )
    save(fig, "uncovered_maf8")


def decision_maf8():
    a, b = load("maf8", "A"), load("maf8", "B")
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    v = polygon_vertices()
    hull = np.vstack((v, v[0]))
    entries = [
        ("A", a["groups"]),
        ("B", b["groups"]),
        ("Exemplo diagnóstico", b["diagnostic_example"]["groups"]),
    ]
    for ax, (label, groups) in zip(axes, entries, strict=True):
        metrics, complex_ = maf8_local_union(groups)
        plane_regions(ax, complex_.cells, metrics)
        for i, poly in enumerate(metrics["local_polygons"]):
            p = np.array(poly + [poly[0]])
            ax.plot(*p.T, color=f"C{i % 10}", linewidth=1)
        ax.plot(*hull.T, color="black")
        annotate(ax, v)
        ax.set(
            xlim=(-1.2, 1.2),
            ylim=(-1.2, 1.2),
            xlabel="Variável x1",
            ylabel="Variável x2",
            title=f"{label} · cobertura PS={100 * metrics['coverage']:.4f}%",
        )
        ax.set_aspect("equal")
    fig.suptitle(
        "MaF8 · espaço de decisão 2D: PS local = fecho dos alvos; verde/laranja coberta, vermelho não coberta"
    )
    save(fig, "decision_maf8")


def decision_maf9():
    v = polygon_vertices()
    hull = np.vstack((v, v[0]))
    problem = MaF(9)  # Constructor/domain polygons only; no objective calls.
    fig, axes = plt.subplots(1, 3, figsize=(17, 5))
    for ax, label, r in zip(
        axes,
        ("A", "B", "Tripla balanceada (diagnóstico)"),
        (
            load("maf9", "A")["decision_space"],
            load("maf9", "B")["decision_space"],
            load("maf9", "B")["balanced_triple_diagnostic"],
        ),
        strict=True,
    ):
        for polygon in problem.polygons:
            ax.add_patch(Polygon(polygon, color="gray", alpha=0.07))
        full = r["coverage"] == 1
        ax.add_patch(Polygon(v, color="#4daf4a" if full else "#e57373", alpha=0.45))
        ax.plot(*hull.T, color="black")
        for i, (p, q) in enumerate(zip(v, np.roll(v, -1, axis=0), strict=True)):
            e = q - p
            ax.plot(*np.array([p - 2 * e, q + 2 * e]).T, color="gray", alpha=0.25, linestyle=":")
        for i, g in enumerate(r["groups"]):
            d = g.get("descent_direction")
            if d is not None:
                d = np.array(d)
                d = d / np.linalg.norm(d) * 0.7
                ax.arrow(
                    0, 0, *d, color=f"C{i % 10}", width=0.012, length_includes_head=True, alpha=0.8
                )
        ax.set(
            xlim=(-2.4, 2.4),
            ylim=(-2.4, 2.4),
            xlabel="Variável x1",
            ylabel="Variável x2",
            title=f"{label}\nÁrea PS local ∩ P: {100 * r['coverage']:.0f}%",
        )
        ax.set_aspect("equal")
    fig.suptitle(
        "MaF9 · decisão: retas de distância, regiões externas excluídas (cinza), direções comuns de descida\n"
        "Área interior de P: verde representada / vermelho não representada; fronteiras locais não caracterizadas",
        fontsize=12,
    )
    save(fig, "decision_maf9")


def frontier():
    fig, ax = plt.subplots(figsize=(9, 5))
    for name in NAMES:
        rows = load(name, "B")["coverage_group_frontier"]
        x = [r["max_groups"] for r in rows if r["coverage"] is not None]
        y = [100 * r["coverage"] for r in rows if r["coverage"] is not None]
        ax.plot(x, y, "o-", label=name.upper(), alpha=0.8)
    ax.set(
        xlabel="Limite de grupos (mantendo cobertura de todos os rótulos)",
        ylabel="Cobertura espectral máxima (%)",
        title="Diagnóstico de compromisso cobertura × grupos; sem restrição adicional de sobreposição",
        ylim=(-2, 104),
    )
    ax.grid(alpha=0.2)
    ax.legend(ncol=2)
    save(fig, "coverage_group_frontier")


def summary():
    text = "# Cobertura geométrica máxima — validação de 16/12/2026\n\n"
    text += "Foram comparadas A (operacional, menor sobreposição) e B (experimental, maior cobertura) sobre oito payoffs/projeções congeladas. Nenhum piloto, consulta ao modelo, indicador de desempenho, MOLA, NBI ou campanha definitiva foi executado. A continua sendo o padrão.\n\n"
    text += "| Benchmark | d | Cobertura A | Cobertura B | Grupos A/B | Sobreposição A/B | Cotas B em 50k | Custo B seleção + células (wall) | Certificação B |\n|---|---:|---:|---:|---:|---:|---|---:|---|\n"
    for name in NAMES:
        a, b = load(name, "A"), load(name, "B")
        wall = (
            b["times"]["selection"]["wall_seconds"]
            + b["times"]["coverage_arrangement"]["wall_seconds"]
        )
        quotas = ", ".join(map(str, b["optimization_budget_by_group"]))
        text += f"| {name.upper()} | {a['dimension']} | {100 * a['coverage']:.6f}% | {100 * b['coverage']:.6f}% | {a['n_groups']}/{b['n_groups']} | {a['maximum_overlap']:.6g}/{b['maximum_overlap']:.6g} | {quotas} | {wall:.4f}s | Ótimo discreto condicionado à geometria numérica |\n"
    text += "\nAs cotas são diagnósticas: não foram gastas em otimização. [Tabela completa](comparison.csv), [todos os diagnósticos](diagnostics.csv), [fronteira cobertura/grupos](coverage_group_frontier.csv) e [casos](cases/). Cada caso separa CPU/wall/RSS, custo de seleção, arranjo, fronteira e evidências de interseção independentes.\n\n"
    text += "## Respostas às nove questões\n\n"
    text += "1. A política A deixa regiões do fecho convexo sem cobertura, apesar de cobrir todos os rótulos.\n2. Isso ocorre em MaF8 (8,578644% cobertos; 91,421356% descobertos) e MaF9 (39,644661% cobertos; 60,355339% descobertos). Os outros seis já têm cobertura integral.\n3. Há uma família admissível de cobertura integral nos oito benchmarks, verificada por todas as células do arranjo.\n4. Sob a hierarquia completa, MaF8 passa de dois para seis grupos (+4), MaF9 de três para seis (+3); os demais mantêm seus grupos. A fronteira independente está no CSV, sem substituir a hierarquia.\n5. MaF8/MaF9 alcançam 100% sem sobreposição de volume. DTLZ5/WFG3 exigem sete segmentos idênticos para os sete rótulos coincidentes; MaF13 exige seis triângulos idênticos. Nesses três casos a sobreposição máxima 1 é inevitável. DTLZ1/2/WFG4 mantêm um grupo integral 7D.\n6. O custo adicional necessário a B é construir o arranjo e resolver os estágios MILP. A tabela registra a soma; comparison.csv separa esse custo do seletor A e dos diagnósticos opcionais. CPU/wall/RSS foram medidos em processos novos por benchmark/política; não são tempos de otimização.\n7. Há relação demonstrável em MaF8: PS local é o fecho dos vértices-alvo e existe um mapa afim das coordenadas espectrais para os alvos de decisão. Cobrir H cobre sua imagem. A recíproca é falsa: o exemplo de três grupos cobre 100% do octógono e só 29,289322% de H. Para MaF9 a relação falha: A e B deixam sem representação toda a área INTERIOR do octógono Pareto, apesar de B cobrir H. Fronteiras podem conter soluções locais; têm área zero e não foram completamente caracterizadas.\n8. A geometria usa ponto flutuante e tolerâncias fixadas no código/configuração; não é um certificado racional exato de volume. Há verificações de conservação, reconstrução de cada simplexo e interseções pelo motor anterior. Os MILPs reportam estágios/limites/gaps; um timeout preserva uma família viável e não declara otimalidade subordinada. Arranjos grandes podem ser inconclusivos, com erro explícito.\n9. B é uma alternativa geométrica para investigação, sem base para promoção automática a padrão. O contraexemplo MaF9, a divisão menor do orçamento e a ausência de novos experimentos impedem alegar melhora de IGD+, HV ou desempenho. A segue operacional, campaign_enabled=false e sem merge na main.\n\n"
    text += "## MaF8: prova e exemplo diagnóstico\n\nO octógono regular de raio unitário tem área 2√2. Cada quadrilátero de quatro vértices consecutivos da família A tem área √2/2; seus interiores são disjuntos. Logo a união tem área √2, exatamente 50%. A prova do PS por distâncias euclidianas e a triangulação em leque do exemplo estão em [metodologia](../../../docs/maximum_geometric_coverage.md). A família B cobre 100% do PS em decisão, com seis grupos de quatro objetivos. O exemplo de três grupos não foi privilegiado no seletor.\n\n"
    text += "## MaF9: certificado em decisão\n\nNo interior do octógono, cada distância absoluta à reta coincide com uma função afim. Em cada grupo A/B, as normais estão contidas em um semicírculo fechado: existe uma direção não nula que não aumenta nenhuma distância e reduz ao menos uma. Um pequeno passo permanece no octógono, que é sempre viável sob as restrições originais. Cada ponto interior é, portanto, dominado no subproblema correspondente. Os vetores de descida e derivadas constam dos JSON. Para a tripla balanceada {f1,f4,f6}, pesos estritamente positivos cancelam as normais e certificam todo o octógono como globalmente eficiente do subproblema. Essa tripla é apenas um diagnóstico. Não se confunde seu PS com o fecho das âncoras nem se caracteriza o PS em todo o domínio externo.\n\n"
    text += "## Certificação e fontes\n\nHá otimalidade combinatória de todos os critérios nos oito casos B, condicionada às células e coeficientes numéricos verificados. Os fatos sobre áreas de MaF8, direções locais de MaF9 e coincidências têm argumentos analíticos separados. Os arquivos NPZ em geometry/ conservam células, volumes, candidatos e incidências, incluindo a região não coberta por A. Não se apresenta aproximação numérica como prova racional exata.\n\n"
    text += "As definições de distâncias e domínio seguem os códigos originais [MaF8](https://github.com/BIMK/PlatEMO/blob/master/PlatEMO/Problems/Multi-objective%20optimization/MaF/MaF8.m) e [MaF9](https://github.com/BIMK/PlatEMO/blob/master/PlatEMO/Problems/Multi-objective%20optimization/MaF/MaF9.m), já fixados no projeto. O motor discreto usa [SciPy milp](https://docs.scipy.org/doc/scipy-1.17.1/reference/generated/scipy.optimize.milp.html). Provas, restrições e limites em [metodologia](../../../docs/maximum_geometric_coverage.md).\n\n"
    text += "[Galeria](figures.md), [manifesto](manifest.json), [validação local](local_tests.xml), [preservação](preservation.json).\n"
    (REPORT / "summary.md").write_text(text, encoding="utf-8", newline="\n")
    gallery = "# Comparações geométricas\n\nEspectral e decisão são espaços distintos. Verde indica cobertura, vermelho ausência e laranja interseções múltiplas nos diagramas planos. Dimensões sete são medidas diretamente, sem apresentar sua projeção 2D/3D como cobertura 7D.\n\n"
    for name, title in (
        ("spectral_dtlz5", "DTLZ5 — comprimento"),
        ("spectral_wfg3", "WFG3 — comprimento"),
        ("spectral_maf8", "MaF8 — tetraedros 3D"),
        ("uncovered_maf8", "MaF8 — células 3D"),
        ("spectral_maf9", "MaF9 — áreas espectrais"),
        ("spectral_maf13", "MaF13 — coincidências"),
        ("decision_maf8", "MaF8 — decisão 2D"),
        ("decision_maf9", "MaF9 — decisão 2D e domínio"),
        ("coverage_group_frontier", "Fronteira cobertura/grupos"),
    ):
        gallery += f"## {title}\n\n![{title}](figures/{name}.png)\n\n"
    (REPORT / "figures.md").write_text(gallery.rstrip() + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    spectral_1d("dtlz5")
    spectral_1d("wfg3")
    spectral_2d("maf9")
    spectral_2d("maf13")
    spectral_maf8()
    decision_maf8()
    decision_maf9()
    frontier()
    summary()
    print("Published nine geometric figures and the consolidated report; model queries: 0")
