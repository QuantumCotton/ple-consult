"""Explicit semantic claims for the rectangular fixture only."""


def counted_box():
    return dict(
        critical={
            k: dict(
                seen=int(k == "structure"),
                verified=int(k == "structure"),
                evidence="rectangle outline"
                if k == "structure"
                else "no such feature in fixture",
            )
            for k in ("structure", "equipment", "services", "symbols", "dimensions")
        },
        residue=[],
    )
