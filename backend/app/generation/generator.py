"""Molecule proposal operators (docs/design/generative-studio.md).

The default generator is a graph genetic algorithm (atom/bond mutations + BRICS crossover): needs
no pretrained weights, is deterministic per seed and explores close analogues of a seed or recombines
fragments for scratch mode. The `Generator` protocol is what a REINVENT-style policy plugs into —
`generate` takes parents and returns SMILES — so swapping the model changes nothing downstream."""

from __future__ import annotations

import random
from functools import lru_cache
from typing import Protocol

from rdkit import Chem, RDLogger
from rdkit.Chem import BRICS

RDLogger.DisableLog("rdApp.*")

ADD_ATOMS = ("C", "N", "O", "F", "Cl", "S")
SWAPS = {"C": ("N", "O"), "N": ("C", "O"), "O": ("S", "N"), "S": ("O",), "F": ("Cl",), "Cl": ("F", "Br"), "Br": ("Cl",)}
FRAGMENTS = ("C1CC1", "c1ccccc1", "c1ccncc1", "C1CCNCC1", "C1CCOC1", "C(F)(F)F", "C(=O)N", "C(=O)O", "C#N", "OC", "N(C)C", "S(=O)(=O)N")


class Generator(Protocol):
    def generate(self, parents: list[str], n: int, rng: random.Random) -> list[str]: ...


def _sanitised(rw: Chem.RWMol) -> str | None:
    try:
        m = rw.GetMol()
        Chem.SanitizeMol(m)
        return Chem.MolToSmiles(m)
    except Exception:  # noqa: BLE001 - invalid valence etc.
        return None


def add_atom(mol: Chem.Mol, rng: random.Random) -> str | None:
    rw = Chem.RWMol(mol)
    cands = [a.GetIdx() for a in rw.GetAtoms() if a.GetTotalNumHs() > 0]
    if not cands:
        return None
    i = rng.choice(cands)
    new = rw.AddAtom(Chem.Atom(rng.choice(ADD_ATOMS)))
    rw.AddBond(i, new, Chem.BondType.SINGLE)
    return _sanitised(rw)


def delete_atom(mol: Chem.Mol, rng: random.Random) -> str | None:
    if mol.GetNumHeavyAtoms() <= 4:
        return None
    rw = Chem.RWMol(mol)
    leaves = [a.GetIdx() for a in rw.GetAtoms() if a.GetDegree() == 1]
    if not leaves:
        return None
    rw.RemoveAtom(rng.choice(leaves))
    return _sanitised(rw)


def change_atom(mol: Chem.Mol, rng: random.Random) -> str | None:
    rw = Chem.RWMol(mol)
    cands = [a.GetIdx() for a in rw.GetAtoms() if a.GetSymbol() in SWAPS and not a.GetIsAromatic()]
    if not cands:
        return None
    i = rng.choice(cands)
    rw.GetAtomWithIdx(i).SetAtomicNum(Chem.GetPeriodicTable().GetAtomicNumber(rng.choice(SWAPS[rw.GetAtomWithIdx(i).GetSymbol()])))
    return _sanitised(rw)


def change_bond(mol: Chem.Mol, rng: random.Random) -> str | None:
    rw = Chem.RWMol(mol)
    bonds = [b.GetIdx() for b in rw.GetBonds() if not b.GetIsAromatic() and not b.IsInRing()]
    if not bonds:
        return None
    b = rw.GetBondWithIdx(rng.choice(bonds))
    b.SetBondType(Chem.BondType.DOUBLE if b.GetBondType() == Chem.BondType.SINGLE else Chem.BondType.SINGLE)
    return _sanitised(rw)


def attach_fragment(mol: Chem.Mol, rng: random.Random) -> str | None:
    cands = [a.GetIdx() for a in mol.GetAtoms() if a.GetTotalNumHs() > 0]
    frag = Chem.MolFromSmiles(rng.choice(FRAGMENTS))
    if not cands or frag is None:
        return None
    combo = Chem.RWMol(Chem.CombineMols(mol, frag))
    f_atoms = [a.GetIdx() + mol.GetNumAtoms() for a in frag.GetAtoms() if a.GetTotalNumHs() > 0]
    if not f_atoms:
        return None
    combo.AddBond(rng.choice(cands), rng.choice(f_atoms), Chem.BondType.SINGLE)
    return _sanitised(combo)


MUTATIONS = (add_atom, delete_atom, change_atom, change_bond, attach_fragment)


def mutate(smiles: str, rng: random.Random, tries: int = 8) -> str | None:
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return None
    for _ in range(tries):
        out = rng.choice(MUTATIONS)(mol, rng)
        if out and out != Chem.MolToSmiles(mol):
            return out
    return None


@lru_cache(maxsize=4096)
def _fragments(smiles: str) -> frozenset[str]:
    """BRICS fragments of one molecule, computed once per molecule (the same parents are crossed many times a round)."""
    mol = Chem.MolFromSmiles(smiles)
    return frozenset(BRICS.BRICSDecompose(mol)) if mol is not None else frozenset()


MAX_POOL_FRAGMENTS = 8  # BRICSBuild's work grows quickly with the pool; a larger one adds time, not variety
CROSSOVER_TRIES = 8


def crossover(a: str, b: str, rng: random.Random, max_tries: int = CROSSOVER_TRIES) -> str | None:
    """BRICS recombination of fragments from both parents. One level of recombination from two or three fragments:
    deeper builds cost ten times more for the same kind of molecule."""
    frags = sorted(_fragments(a) | _fragments(b))
    if len(frags) < 2:
        return None
    pool = [p for p in (Chem.MolFromSmiles(f) for f in frags) if p is not None]
    rng.shuffle(pool)
    pool = pool[:MAX_POOL_FRAGMENTS]
    if len(pool) < 2:
        return None
    for _ in range(max_tries):
        try:
            builder = BRICS.BRICSBuild(pool[: rng.randint(2, min(3, len(pool)))], maxDepth=1, scrambleReagents=False)  # we shuffle with our own rng: BRICS would use the global one
            m = next(builder, None)
        except Exception:  # noqa: BLE001
            continue
        if m is not None:
            try:
                m.UpdatePropertyCache(strict=True)
                Chem.SanitizeMol(m)
                return Chem.MolToSmiles(m)
            except Exception:  # noqa: BLE001
                continue
    return None


class GraphGA:
    """Mutation (≈70%) and crossover (≈30%) over the current parents."""

    def __init__(self, crossover_rate: float = 0.3):
        self.crossover_rate = crossover_rate

    def generate(self, parents: list[str], n: int, rng: random.Random) -> list[str]:
        out: list[str] = []
        if not parents:
            return out
        attempts = 0
        while len(out) < n and attempts < n * 6:
            attempts += 1
            if len(parents) > 1 and rng.random() < self.crossover_rate:
                c = crossover(rng.choice(parents), rng.choice(parents), rng)
            else:
                c = mutate(rng.choice(parents), rng)
            if c:
                out.append(c)
        return out


class ScaffoldGA(GraphGA):
    """Graph mutations constrained to retain a required molecular substructure.

    Mutations that alter or remove the core are discarded. This deliberately uses the same
    mutation operators as seed generation, so the rest of the candidate validation/scoring loop
    remains identical and the returned molecules can be audited against the requested core.
    """

    def __init__(self, scaffold_smiles: str, max_attempts_per_candidate: int = 40):
        scaffold = Chem.MolFromSmiles(scaffold_smiles)
        if scaffold is None:
            raise ValueError("invalid scaffold SMILES")
        self.scaffold = scaffold
        self.max_attempts_per_candidate = max_attempts_per_candidate

    def generate(self, parents: list[str], n: int, rng: random.Random) -> list[str]:
        out: list[str] = []
        if not parents:
            return out
        attempts = 0
        while len(out) < n and attempts < n * self.max_attempts_per_candidate:
            attempts += 1
            source = rng.choice(parents)
            mol = Chem.MolFromSmiles(source)
            if mol is None:
                continue
            core_atoms = frozenset(mol.GetSubstructMatch(self.scaffold))
            if not core_atoms:
                continue
            candidate = self._mutate_outside_core(mol, core_atoms, rng)
            mol = Chem.MolFromSmiles(candidate) if candidate else None
            if mol is not None and mol.HasSubstructMatch(self.scaffold):
                out.append(Chem.MolToSmiles(mol))
        return out

    @staticmethod
    def _mutate_outside_core(mol: Chem.Mol, core_atoms: frozenset[int], rng: random.Random) -> str | None:
        """Keep one concrete core atom mapping intact; substructure post-filtering alone could
        incorrectly accept a mutation that damaged this core when a second copy was present."""
        actions = ["add", "attach"]
        if any(a.GetIdx() not in core_atoms and a.GetDegree() == 1 for a in mol.GetAtoms()):
            actions.append("delete")
        if any(a.GetIdx() not in core_atoms and a.GetSymbol() in SWAPS and not a.GetIsAromatic() for a in mol.GetAtoms()):
            actions.append("atom")
        if any(b.GetBeginAtomIdx() not in core_atoms and b.GetEndAtomIdx() not in core_atoms and not b.GetIsAromatic() and not b.IsInRing() for b in mol.GetBonds()):
            actions.append("bond")

        action = rng.choice(actions)
        if action == "add":
            return add_atom(mol, rng)
        if action == "attach":
            return attach_fragment(mol, rng)
        rw = Chem.RWMol(mol)
        if action == "delete":
            choices = [a.GetIdx() for a in mol.GetAtoms() if a.GetIdx() not in core_atoms and a.GetDegree() == 1]
            if choices:
                rw.RemoveAtom(rng.choice(choices))
                return _sanitised(rw)
        elif action == "atom":
            choices = [a.GetIdx() for a in mol.GetAtoms() if a.GetIdx() not in core_atoms and a.GetSymbol() in SWAPS and not a.GetIsAromatic()]
            if choices:
                atom = rw.GetAtomWithIdx(rng.choice(choices))
                atom.SetAtomicNum(Chem.GetPeriodicTable().GetAtomicNumber(rng.choice(SWAPS[atom.GetSymbol()])))
                return _sanitised(rw)
        elif action == "bond":
            choices = [b.GetIdx() for b in mol.GetBonds() if b.GetBeginAtomIdx() not in core_atoms and b.GetEndAtomIdx() not in core_atoms and not b.GetIsAromatic() and not b.IsInRing()]
            if choices:
                bond = rw.GetBondWithIdx(rng.choice(choices))
                bond.SetBondType(Chem.BondType.DOUBLE if bond.GetBondType() == Chem.BondType.SINGLE else Chem.BondType.SINGLE)
                return _sanitised(rw)
        return None


def scratch_population(library: list[str], size: int, rng: random.Random) -> list[str]:
    """From-scratch mode starts from fragment recombinations of a seed library (drug-like space)."""
    pop: list[str] = []
    attempts = 0
    while len(pop) < size and attempts < size * 20 and len(library) >= 2:
        attempts += 1
        c = crossover(rng.choice(library), rng.choice(library), rng)
        if c:
            pop.append(c)
    return pop or list(library[:size])
