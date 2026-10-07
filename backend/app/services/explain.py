"""Atom-level heatmap for the Molecule Report: attribution from the model + an SVG drawing."""

from __future__ import annotations

from rdkit import Chem
from rdkit.Chem.Draw import rdMolDraw2D


def heatmap_svg(smiles: str, normalised: list[float], size: tuple[int, int] = (420, 320)) -> str:
    """Red = pushes the value up, blue = pushes it down; intensity is the normalised attribution."""
    mol = Chem.MolFromSmiles(smiles)
    colors, radii = {}, {}
    for i, s in enumerate(normalised):
        if abs(s) < 0.05:
            continue
        a = min(1.0, abs(s))
        colors[i] = (1.0, 1.0 - 0.75 * a, 1.0 - 0.75 * a) if s > 0 else (1.0 - 0.75 * a, 1.0 - 0.75 * a, 1.0)
        radii[i] = 0.25 + 0.2 * a
    d = rdMolDraw2D.MolDraw2DSVG(*size)
    rdMolDraw2D.PrepareAndDrawMolecule(d, mol, highlightAtoms=list(colors), highlightAtomColors=colors, highlightAtomRadii=radii)
    d.FinishDrawing()
    return d.GetDrawingText()
