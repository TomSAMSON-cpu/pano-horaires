#!/usr/bin/env python3
"""Pano : horaires theoriques Irigo, un petit fichier par quai et par ligne.

Telecharge le GTFS d'Irigo (tous les arrets, toutes les lignes) et ecrit
horaires/<QUAI>_<LIGNE>.txt, par exemple horaires/MONTAIG_07.txt.
Pano telecharge le fichier qui correspond a l'arret et a la ligne choisis sur sa page.

Format (texte, une info par ligne) :
  PANO1
  Q MONTAIG                 quai (code SIRI = stop_id du GTFS)
  L 07                      ligne (route_id du GTFS = LineRef SIRI)
  V 20261201 20270131       premier et dernier jour couverts (AAAAMMJJ)
  J 0001222...              profil de chaque jour a partir du premier (0-9, a-z, A-Z)
  S 2333331                 semaine type apres le dernier jour (dimanche ... samedi)
  N Bene|Bene via ZI        destinations
  P 377,406,4546            un profil par ligne "P", dans l'ordre (peut etre vide)
Chaque passage : minutes depuis minuit + 4096 x numero de destination.

Usage : python3 generer.py [gtfs.zip]   (sans argument : telecharge celui d'Irigo)
Aucune bibliotheque a installer.
"""
import csv, io, os, re, sys, zipfile, urllib.request
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

URL_GTFS = "https://chouette.enroute.mobi/api/v1/datas/Irigo/gtfs.zip"
DOSSIER = "horaires"
CHIFFRES = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
MAX_DESTINATIONS = 16


def lire(z, nom):
    if nom not in z.namelist():
        return []
    with z.open(nom) as f:
        yield from csv.DictReader(io.TextIOWrapper(f, "utf-8-sig"))


def jour(s):
    return date(int(s[:4]), int(s[4:6]), int(s[6:8]))


def minutes(h):
    p = h.strip().split(":")
    return int(p[0]) * 60 + int(p[1]) if len(p) >= 2 and p[0] else None


def nom_fichier(texte):
    # Lettres, chiffres et "-" gardes ; le reste en ~XX (meme regle dans Pano)
    return "".join(c if re.match(r"[A-Za-z0-9-]", c) else "~%02X" % ord(c) for c in texte)


def main():
    if len(sys.argv) > 1:
        donnees = open(sys.argv[1], "rb").read()
    else:
        req = urllib.request.Request(URL_GTFS, headers={"User-Agent": "pano-horaires"})
        donnees = urllib.request.urlopen(req, timeout=120).read()
    z = zipfile.ZipFile(io.BytesIO(donnees))

    noms_arrets = {r["stop_id"]: r.get("stop_name", "").strip() for r in lire(z, "stops.txt")}
    trajets = {}
    for r in lire(z, "trips.txt"):
        trajets[r["trip_id"]] = (r["route_id"].strip(), r["service_id"], re.sub(r"\s+", " ", r.get("trip_headsign", "") or "").strip())

    # Passages de chaque trajet : (ordre, arret, minutes, montee possible)
    passages = defaultdict(list)
    for r in lire(z, "stop_times.txt"):
        if r["trip_id"] not in trajets:
            continue
        m = minutes(r.get("departure_time") or r.get("arrival_time") or "")
        if m is None:
            continue
        monte = (r.get("pickup_type") or "0").strip() != "1"
        passages[r["trip_id"]].append((int(r["stop_sequence"]), r["stop_id"].strip(), m, monte))

    # Par (quai, ligne) et par service : liste de (minutes, destination)
    par_quai = defaultdict(lambda: defaultdict(list))
    for trip, liste in passages.items():
        ligne, service, destination = trajets[trip]
        liste.sort()
        if not destination:
            destination = noms_arrets.get(liste[-1][1], "")
        for i, (_, arret, m, monte) in enumerate(liste):
            if i == len(liste) - 1 or not monte or m >= 1440:
                continue  # terminus (on y descend), pas de montee, ou apres minuit
            par_quai[(arret, ligne)][service].append((m, destination))

    # Services actifs chaque jour
    actifs = defaultdict(set)
    jours_cal = []
    noms = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
    for r in lire(z, "calendar.txt"):
        d0, d1 = jour(r["start_date"]), jour(r["end_date"])
        jours_cal += [d0, d1]
        d = d0
        while d <= d1:
            if r[noms[d.weekday()]] == "1":
                actifs[d].add(r["service_id"])
            d += timedelta(days=1)
    for r in lire(z, "calendar_dates.txt"):
        d = jour(r["date"])
        jours_cal.append(d)
        if r["exception_type"] == "1":
            actifs[d].add(r["service_id"])
        else:
            actifs[d].discard(r["service_id"])

    # Jours couverts : du 1er du mois en cours (ou du debut des donnees) a la fin des donnees.
    # (Debut fixe dans le mois : les fichiers ne changent pas tous les jours.)
    aujourdhui = datetime.now(ZoneInfo("Europe/Paris")).date()
    debut = max(min(jours_cal), aujourdhui.replace(day=1))
    fin = max(jours_cal)
    if fin < debut:
        sys.exit("Donnees perimees : le GTFS s'arrete le %s" % fin)
    jours = [debut + timedelta(days=i) for i in range((fin - debut).days + 1)]

    os.makedirs(DOSSIER, exist_ok=True)
    anciens = set(os.listdir(DOSSIER))
    ecrits = set()
    for (arret, ligne), services in sorted(par_quai.items()):
        destinations, profils, codes = [], [], []
        index_profil = {}
        for d in jours:
            liste = sorted(set(p for s in actifs.get(d, ()) for p in services.get(s, ())))
            valeurs = []
            for m, dest in liste:
                if dest not in destinations and len(destinations) < MAX_DESTINATIONS:
                    destinations.append(dest)
                n = destinations.index(dest) if dest in destinations else MAX_DESTINATIONS - 1
                valeurs.append(m + 4096 * n)
            cle = tuple(valeurs)
            if cle not in index_profil:
                index_profil[cle] = len(profils)
                profils.append(cle)
            codes.append(index_profil[cle])
        # Jours reellement couverts pour ce quai et cette ligne : du premier au dernier jour
        # avec des bus (le GTFS peut annoncer une fin plus lointaine que les horaires publies)
        pleins = [i for i, c in enumerate(codes) if profils[c]]
        if not pleins:
            continue  # aucun depart sur la periode
        if len(profils) > len(CHIFFRES):
            print("trop de profils differents pour", arret, ligne, "- ignore")
            continue
        i0, i1 = pleins[0], pleins[-1]
        codes_q, jours_q = codes[i0:i1 + 1], jours[i0:i1 + 1]
        # Semaine type (apres le dernier jour) : le profil le plus frequent de chaque jour
        # de la semaine sur cette periode
        semaine = []
        for wd in [6, 0, 1, 2, 3, 4, 5]:  # dimanche ... samedi
            c = Counter(codes_q[i] for i, d in enumerate(jours_q) if d.weekday() == wd)
            semaine.append(c.most_common(1)[0][0] if c else 0)

        lignes = ["PANO1", "Q " + arret, "L " + ligne,
                  "V %s %s" % (jours_q[0].strftime("%Y%m%d"), jours_q[-1].strftime("%Y%m%d")),
                  "J " + "".join(CHIFFRES[c] for c in codes_q),
                  "S " + "".join(CHIFFRES[c] for c in semaine),
                  "N " + "|".join(destinations)]
        lignes += ["P " + ",".join(str(v) for v in p) for p in profils]
        nom = "%s_%s.txt" % (nom_fichier(arret), nom_fichier(ligne))
        chemin = os.path.join(DOSSIER, nom)
        texte = "\n".join(lignes) + "\n"
        if not os.path.exists(chemin) or open(chemin, encoding="utf-8").read() != texte:
            with open(chemin, "w", encoding="utf-8", newline="\n") as f:
                f.write(texte)
        ecrits.add(nom)

    for nom in anciens - ecrits:  # quais ou lignes disparus
        os.remove(os.path.join(DOSSIER, nom))
    with open("info.txt", "w", encoding="utf-8") as f:
        f.write("Horaires Irigo du %s au %s, %d fichiers\n" % (debut, fin, len(ecrits)))
    print("%d fichiers, du %s au %s" % (len(ecrits), debut, fin))


if __name__ == "__main__":
    main()
