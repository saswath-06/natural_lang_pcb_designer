"""Smoke test for KiCad paper auto-sizing.

Builds three synthetic CircuitDesigns of different sizes and confirms the
writer picks an appropriately sized paper for each, and that no two
component placements collide on the page.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.kicad_writer import write_kicad_schematic
from app.models import CircuitDesign, ComponentInstance, Net, NetConnection


def _led_chain(n_pairs: int) -> CircuitDesign:
    """Design with `n_pairs` (Resistor + LED) pairs hanging off an STM32."""
    components: list[ComponentInstance] = [
        ComponentInstance(ref="U1", type="STM32F103", label="MCU", value="STM32F103C8T6"),
        ComponentInstance(ref="J1", type="USB-C Input", label="Power In"),
    ]
    nets: list[Net] = [
        Net(name="VCC", kind="power", connections=[
            NetConnection(ref="J1", pin="VBUS"),
            NetConnection(ref="U1", pin="VDD"),
        ]),
        Net(name="GND", kind="ground", connections=[
            NetConnection(ref="J1", pin="GND"),
            NetConnection(ref="U1", pin="VSS"),
        ]),
    ]
    for i in range(1, n_pairs + 1):
        components.append(ComponentInstance(ref=f"R{i}", type="Resistor", value="330", label=f"LED{i} Resistor"))
        components.append(ComponentInstance(ref=f"D{i}", type="LED", label=f"LED {i}"))
        nets.append(Net(name=f"LED{i}_DRV", kind="signal", connections=[
            NetConnection(ref=f"R{i}", pin="1"),
            NetConnection(ref="U1", pin=f"PB{i-1}"),
        ]))
    return CircuitDesign(
        project_name=f"led_chain_{n_pairs}",
        description=f"{n_pairs} LED+R pairs",
        components=components,
        nets=nets,
    )


def _paper_of(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    m = re.search(r'\(paper\s+"([^"]+)"', text)
    assert m, "no (paper ...) line in output"
    return m.group(1)


def _positions_of(path: Path) -> list[tuple[str, float, float]]:
    """Return (lib_id_tail, x, y) tuples of every placed symbol."""
    text = path.read_text(encoding="utf-8")
    results: list[tuple[str, float, float]] = []
    pattern = re.compile(
        r'\(symbol\s+\(lib_id\s+"Boardsmith:([^"]+)"\)\s+\(at\s+([\d.\-]+)\s+([\d.\-]+)\s+\d+\)',
    )
    for m in pattern.finditer(text):
        results.append((m.group(1), float(m.group(2)), float(m.group(3))))
    return results


def main() -> None:
    out_dir = ROOT / ".smoke" / "kicad"
    out_dir.mkdir(parents=True, exist_ok=True)

    cases: list[tuple[int, str, bool]] = [
        # (n_pairs, expected_paper, expect_subcolumn_wrap)
        (1, "A4", False),    # 4 components → A4 fits comfortably
        (8, "A2", False),    # 18 components → A2
        (16, "A0", False),   # 34 components → A0 (still no wrap)
        (40, "A0", True),    # 82 components → A0 + sub-column wrap
    ]
    for n_pairs, expected_paper, expect_wrap in cases:
        design = _led_chain(n_pairs)
        out = out_dir / f"{design.project_name}.kicad_sch"
        write_kicad_schematic(design, out)
        paper = _paper_of(out)
        positions = _positions_of(out)
        assert len(positions) == len(design.components), \
            f"placed {len(positions)} but design has {len(design.components)}"
        # No two components at the exact same (x, y).
        coord_set = {(round(x, 2), round(y, 2)) for _, x, y in positions}
        assert len(coord_set) == len(positions), "duplicate placements"
        # Wrap detection: did any component end up at an X different from the
        # canonical column origins (60.96 / 152.4 / 233.68)?
        canonical = {60.96, 152.4, 233.68}
        wrapped = any(round(x, 2) not in canonical for _, x, _ in positions)
        max_x = max(x for _, x, _ in positions)
        max_y = max(y for _, _, y in positions)
        print(f"  pairs={n_pairs:2d} components={len(design.components):3d} "
              f"paper={paper:>2s} max=({max_x:.1f}, {max_y:.1f}) wrapped={wrapped}")
        assert paper == expected_paper, \
            f"pairs={n_pairs}: expected paper {expected_paper}, got {paper}"
        assert wrapped == expect_wrap, \
            f"pairs={n_pairs}: expected wrap={expect_wrap}, got {wrapped}"

    print("OK: kicad paper auto-sizing works for small/medium/large/huge designs.")


if __name__ == "__main__":
    main()
