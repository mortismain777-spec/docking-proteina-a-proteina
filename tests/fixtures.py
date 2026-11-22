"""Datos sintéticos comunes; no son resultados científicos ni acceden a la red."""

import requests

PDB = "ATOM      1  CA  ALA A   1      12.000  13.000  14.000  1.00 90.00           C  \nEND\n"

INPUT = (
    "tipo,identificador,nombre_comun,categoria\nligando,P09651,Ligando1,\nreceptor,P00533,EGFR,A\n"
)

HTML = "<table><tr><th>Rank</th><th>Docking <b>Score</b></th><th>Confidence Score</th></tr><tr><td>1</td><td>-120.5</td><td>99</td></tr><tr><td>2</td><td>-180.25</td><td>10</td></tr></table>"


def response(status=200, text="", url="https://alphafold.ebi.ac.uk/api/prediction/P00533"):
    r = requests.Response()
    r.status_code = status
    r._content = text.encode()
    r.url = url
    return r


def model():
    line = PDB.splitlines()[0]
    return (
        "\n".join(
            [
                line[:17] + "ALA" + line[20:22] + "   1" + line[26:60] + " 80.00" + line[66:],
                line[:17] + "GLY" + line[20:22] + "   2" + line[26:60] + " 40.00" + line[66:],
                "END",
            ]
        )
        + "\n"
    )
