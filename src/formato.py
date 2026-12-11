"""Números no padrão brasileiro (ponto no milhar, vírgula nos centavos)."""


def brl(v: float, casas: int = 2) -> str:
    """53691.39 -> 'R$ 53.691,39'"""
    return "R$ " + num(v, casas)


def num(v: float, casas: int = 0) -> str:
    """53691.39 -> '53.691' (ou '53.691,4' com casas=1)"""
    return f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def brl_curto(v: float) -> str:
    """Para cartões pequenos: R$ 1,30 mi · R$ 85,2 mil · R$ 950."""
    v = float(v)
    if abs(v) >= 1e6:
        return "R$ " + f"{v / 1e6:.2f}".replace(".", ",") + " mi"
    if abs(v) >= 1e4:
        return "R$ " + f"{v / 1e3:.1f}".replace(".", ",") + " mil"
    return brl(v, 0)
