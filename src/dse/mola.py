"""Evaluation-limited adapter to a pinned, locally obtained author implementation.

No author source or MATLAB data is redistributed. The in-memory AST changes below
are integration patches to that source, not a replacement search implementation.
"""

import ast
import copy
import hashlib
from pathlib import Path

import numpy as np
from scipy.io import loadmat

from .environment import ROOT
from .optimizers import OriginalDomainRepair, SelectedProblem

UPSTREAM_COMMIT = "0e69b6331904b28932ad8803d77ddf020c35de18"
SOURCE_SHA256 = "82c223ae7d0df8307f3a0745656cdcdd42e474d08cd06f191ffcd2507e92aaf7"
FIGURE_SHA256 = "e47bee9b0a92f12aa1f669283064ae3623018878c22135342a17410dde66ed9b"
DEFAULT_SOURCE = "tmp/mola-upstream/lichtenberg/mola.py"
PATCH_POLICY = "author-python-evaluation-adapter-v2"


def provenance(source=DEFAULT_SOURCE):
    source = Path(source)
    source = source if source.is_absolute() else ROOT / source
    if not source.is_file() or not source.with_name("LFND.mat").is_file():
        raise FileNotFoundError("Obtain the pinned author files with scripts/obtain_mola.py first")
    text = source.read_text(encoding="utf-8")
    sha = hashlib.sha256(text.encode()).hexdigest()  # canonical LF across checkouts
    figure_sha = hashlib.sha256(source.with_name("LFND.mat").read_bytes()).hexdigest()
    if (sha, figure_sha) != (SOURCE_SHA256, FIGURE_SHA256):
        raise ValueError("MOLA author source/figure differs from the audited pinned hashes")
    return dict(repository="https://github.com/PEREIRAJLJ/lichtenberg-algorithms",
                commit=UPSTREAM_COMMIT, source_sha256_lf=sha, figure_sha256=figure_sha,
                patch_policy=PATCH_POLICY, license="not declared in the Python repository",
                redistribution="author source and data remain local")


class _RandomIsolation(ast.NodeTransformer):
    def visit_Attribute(self, node):
        if isinstance(node.value, ast.Name) and node.value.id == "np" and node.attr == "random":
            return ast.copy_location(ast.Name(id="_rng", ctx=ast.Load()), node)
        return self.generic_visit(node)


def author_runtime(source, rng, *, fix_crowding=True, prefetch=None):
    """Load unchanged author helpers and derive a resumable one-generation entry."""
    provenance(source)
    source = Path(source)
    source = source if source.is_absolute() else ROOT / source
    tree = ast.parse(source.read_text(encoding="utf-8"))
    # pandas is imported but never used by any author routine.
    tree.body = [n for n in tree.body if not (isinstance(n, ast.Import) and
                 any(a.name == "pandas" for a in n.names))]
    tree = _RandomIsolation().visit(tree)
    function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and
                    n.name == "multi_objective_lichtenberg_algorithm")
    # Preserve the complete original initialization and generation body. Only
    # their boundary changes: serialize explicit arrays instead of a live loop.
    loop_index = next(i for i, n in enumerate(function.body) if isinstance(n, ast.For) and
                      isinstance(n.target, ast.Name) and n.target.id == "t")
    initialization = function.body[:loop_index]
    generation = function.body[loop_index]
    # Batch independent model vectors through the existing problem interface;
    # keep the author's Fun/penalty calls and all archive/search operators.
    fitness_loop = next(i for i, n in enumerate(generation.body) if isinstance(n, ast.For) and
                        isinstance(n.target, ast.Name) and n.target.id == "j")
    generation.body.insert(fitness_loop, ast.Expr(value=ast.Call(func=ast.Name(id="_prefetch", ctx=ast.Load()),
        args=[ast.Name(id="POS", ctx=ast.Load())], keywords=[])))
    function.args.args.append(ast.arg(arg="_state"))
    function.args.defaults.append(ast.Constant(value=None))
    restore = ast.parse("""
POS = _state['POS'][:pop].copy()
POS_fit = np.zeros((pop, n_objectives))
PBEST = _state['PBEST'][:pop].copy()
PBEST_fit = _state['PBEST_fit'][:pop].copy()
REP = _state['REP']
iteration = _state['iteration']
LF = _figure
""").body
    function.body = [ast.If(test=ast.Compare(left=ast.Name(id="_state", ctx=ast.Load()),
        ops=[ast.Is()], comparators=[ast.Constant(value=None)]), body=initialization, orelse=restore), generation]
    function.body.extend(ast.parse("""
if REP['pos'].shape[0] > Nr:
    REP = deleteFromRepository(REP, REP['pos'].shape[0] - Nr, ngrid)
return dict(POS=POS, POS_fit=POS_fit, PBEST=PBEST, PBEST_fit=PBEST_fit,
            REP=REP, iteration=iteration)
""").body)
    if fix_crowding:
        # Proven defect: a lower boundary received -inf crowding and was deleted
        # first. Both boundaries must have +inf distance. The upstream MATLAB
        # release has the same defect; this follows the crowding convention.
        deletion = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and
                        n.name == "deleteFromRepository")
        assignment = next(n for n in ast.walk(deletion) if isinstance(n, ast.Assign) and
                          any(isinstance(t, ast.Name) and t.id == "m_down_sorted" for t in n.targets))
        boundary = assignment.value.args[0].elts[0].elts[0]
        assignment.value.args[0].elts[0].elts[0] = ast.UnaryOp(op=ast.USub(), operand=boundary)
    # A source-relative loader also fixes the second, cwd-relative author load.
    figure = loadmat(source.with_name("LFND.mat"), variable_names=["LFND"])["LFND"]

    def local_loadmat(*args, **kwargs):
        return {"LFND": figure}

    # Replace the imported loader, leaving the author's calls and algorithms intact.
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == "scipy.io":
            node.names = [a for a in node.names if a.name != "loadmat"]
    tree.body = [n for n in tree.body if not (isinstance(n, ast.ImportFrom) and not n.names)]
    namespace = {"__file__": str(source.resolve()), "__name__": "_local_mola_author",
                 "_rng": rng, "_figure": figure, "loadmat": local_loadmat,
                 "_prefetch": prefetch if prefetch is not None else lambda x: None}
    exec(compile(ast.fix_missing_locations(tree), str(source), "exec"), namespace)
    return namespace


class MOLA:
    """Keep all author search/archive routines; account via SelectedProblem."""

    def __init__(self, problem, subset, ledger, population, seed, *, source=DEFAULT_SOURCE,
                 refinement=.4, grids=30, archive_size=100, checkpoint_interval=1000):
        if (not isinstance(population, int) or population < 2 or
                not isinstance(archive_size, int) or archive_size < 2 or
                not isinstance(grids, int) or grids < 2 or not 0 <= refinement <= 1 or
                not isinstance(checkpoint_interval, int) or checkpoint_interval < 1):
            raise ValueError("Invalid MOLA parameters")
        self.provenance = provenance(source)
        self.problem = SelectedProblem(problem, subset, ledger)
        self.population, self.seed, self.source = population, seed, str(source)
        self.refinement, self.grids, self.archive_size = refinement, grids, archive_size
        self.checkpoint_interval = checkpoint_interval
        self.rng = np.random.RandomState(seed)  # identical API/stream to seeded author np.random
        self.state, self.runtime, self.last_vector, self.batch_vectors = None, None, None, None
        self.evaluations, self.domain_repairs = 0, 0
        self.budget_stop_reason = None

    def __getstate__(self):
        state = self.__dict__.copy()
        state["runtime"] = None  # Never embed author source/functions or MATLAB data in checkpoints.
        return state

    def _fitness(self, row):
        if self.batch_vectors is not None:
            self.last_vector = self.batch_vectors[row.tobytes()]
            return self.last_vector["F"][0]
        repaired = OriginalDomainRepair()._do(self.problem, row[None, :].copy(), random_state=self.rng)
        if not np.array_equal(row, repaired[0]):
            self.domain_repairs += 1
            row[:] = repaired[0]  # keep stored POS and its fitness associated
        self.last_vector = self.problem.evaluate(row[None, :], return_as_dictionary=True)
        return self.last_vector["F"][0]

    def _prefetch(self, rows):
        repaired = OriginalDomainRepair()._do(self.problem, rows.copy(), random_state=self.rng)
        self.domain_repairs += int(np.any(rows != repaired, axis=1).sum())
        rows[:] = repaired
        vectors = self.problem.evaluate(rows, return_as_dictionary=True)
        self.batch_vectors = {row.tobytes(): {key: value[i:i+1] for key, value in vectors.items()}
                              for i, row in enumerate(rows)}

    def _constraints(self, row):
        # The author's Fun calls fitness immediately before constraints at this row.
        # F/G/H came from one complete model query through SelectedProblem.
        return (self.last_vector.get("G", np.empty((1, 0)))[0],
                self.last_vector.get("H", np.empty((1, 0)))[0])

    def advance(self, count):
        if self.runtime is None:
            self.prepare()
        self.problem.phase = "optimization_initialization" if self.state is None else "optimization"
        self.state = self.runtime["multi_objective_lichtenberg_algorithm"](
            self._fitness, len(self.problem.subset), self.problem.n_var, count,
            self.problem.xl, self.problem.xu, self.refinement, int(self.state is not None),
            self.grids, self.archive_size, 0, self._constraints, self.state)
        self.batch_vectors = None
        self.evaluations += count
        for name in ("POS", "POS_fit", "PBEST", "PBEST_fit"):
            if self.state[name].shape[0] != count:
                raise ArithmeticError("MOLA partial-generation state has inconsistent row counts")

    def prepare(self):
        if self.runtime is None:
            self.runtime = author_runtime(self.source, self.rng, prefetch=self._prefetch)

    def evolve(self, allocation, checkpoint=None):
        last_checkpoint = self.evaluations
        while self.evaluations < allocation:
            self.advance(min(self.population, allocation - self.evaluations))
            if checkpoint is not None and self.evaluations - last_checkpoint >= self.checkpoint_interval:
                checkpoint(self)
                last_checkpoint = self.evaluations
        self.budget_stop_reason = "allocation_completed"
        if checkpoint is not None:
            checkpoint(self)
        if self.state is None:
            return np.empty((0, self.problem.n_var))
        return self.state["REP"]["pos"].copy()

    def diagnostics(self):
        return {"provenance": copy.deepcopy(self.provenance), "seed": self.seed,
                "population": self.population, "refinement": self.refinement, "grids": self.grids,
                "archive_limit": self.archive_size, "archive_count": len(self.state["REP"]["pos"]) if self.state else 0,
                "iterations": self.state["iteration"] if self.state else 0,
                "domain_repairs": self.domain_repairs, "integer_variables": None,
                "checkpoint_interval_evaluations": self.checkpoint_interval}
