#!/usr/bin/env python3
"""Charge une archive de réversibilité dans une base MariaDB ou MySQL vide.

Ce programme voyage dans l'archive, sous outils/charger_archive.py. Il ne dépend que de la bibliothèque
standard de Python 3 : il écrit le SQL sur sa sortie, et le client de la base le lit.

    python3 charger_archive.py archive.zip | mariadb -u utilisateur -p base_vide

Il rejoue le schéma, puis insère chaque table depuis son fichier CSV. Les colonnes retirées de
l'archive, secrets et empreintes, restent à leur valeur par défaut.
"""
import codecs
import csv
import json
import sys
import zipfile

NUL = "\\N"
csv.field_size_limit(2 ** 31 - 1)


def _chaine(valeur: str, binaire: bool) -> str:
    if valeur == NUL:
        return "NULL"
    if binaire:
        return "X'" + valeur + "'"
    echappee = valeur.replace("\\", "\\\\").replace("'", "''").replace("\0", "\\0")
    return "'" + echappee + "'"


def ecrire_sql(chemin: str, sortie, taille_lot: int = 200) -> None:
    with zipfile.ZipFile(chemin) as archive:
        manifeste = json.loads(archive.read("MANIFESTE.json"))
        sortie.write("SET NAMES utf8mb4;\nSET FOREIGN_KEY_CHECKS=0;\nSET UNIQUE_CHECKS=0;\nSET sql_mode='NO_AUTO_VALUE_ON_ZERO';\n")
        sortie.write(archive.read("schema/schema.sql").decode("utf-8"))
        sortie.write("\n")
        for table, fiche in manifeste["tables"].items():
            colonnes = ", ".join(f"`{c}`" for c in fiche["colonnes"])
            binaires = [c in fiche.get("binaires", []) for c in fiche["colonnes"]]
            with archive.open(fiche["fichier"]) as brut:
                lecteur = csv.reader(codecs.getreader("utf-8")(brut, errors="strict"), lineterminator="\n")
                next(lecteur)
                lot = []
                for ligne in lecteur:
                    lot.append("(" + ",".join(_chaine(v, b) for v, b in zip(ligne, binaires)) + ")")
                    if len(lot) >= taille_lot:
                        sortie.write(f"INSERT INTO `{table}` ({colonnes}) VALUES\n" + ",\n".join(lot) + ";\n")
                        lot = []
                if lot:
                    sortie.write(f"INSERT INTO `{table}` ({colonnes}) VALUES\n" + ",\n".join(lot) + ";\n")
        sortie.write("SET FOREIGN_KEY_CHECKS=1;\nSET UNIQUE_CHECKS=1;\n")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage : charger_archive.py archive.zip | mariadb base_vide")
    ecrire_sql(sys.argv[1], sys.stdout)
