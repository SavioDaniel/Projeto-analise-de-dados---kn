from src import formato


def test_numeros_no_padrao_brasileiro():
    assert formato.brl(53691.39) == "R$ 53.691,39"
    assert formato.num(53691.39) == "53.691" and formato.num(1234.56, 1) == "1.234,6"
    assert formato.brl(0.5) == "R$ 0,50"
