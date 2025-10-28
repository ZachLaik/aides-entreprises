"""
Script Streamlit pour créer une plateforme interactive permettant de trouver
et filtrer les aides aux entreprises. Ce script s’appuie sur les jeux de
données fournis par le portail aides‑entreprises (aides.csv et fichiers
de référence) et utilise pandas pour préparer les données.  Il tente de
télécharger automatiquement les fichiers manquants depuis les URLs
officielles. Si certains fichiers ne peuvent pas être obtenus (par
exemple territorires.csv qui nécessite un téléchargement manuel),
l’application reste fonctionnelle en affichant les identifiants bruts.

Pour exécuter ce script :

    pip install streamlit pandas requests
    streamlit run aides_platform_app.py

Assurez‑vous que le fichier aides.csv se trouve dans le même dossier que
ce script, ainsi que les fichiers de référence (projets.csv, profils.csv,
natures.csv, domaines.csv, financeurs.csv, niveaux.csv, contacts.csv,
territoires.csv, groupement_territoire.csv) si vous les avez téléchargés.

"""

import os
import re
import urllib.parse
from typing import Dict, List

import pandas as pd
import requests


###############################################################################
# Configuration des sources
###############################################################################

# Liste des fichiers à récupérer avec leurs URLs sur le portail open data.
# Les trois formats disponibles sur la page “Données en stock” sont CSV
# (plusieurs Mo), JSON et XML. Les liens ci‑dessous correspondent à la
# première colonne (CSV) pour chaque ressource.  Si certaines ressources
# ne sont pas indispensables pour vos besoins, vous pouvez commenter la
# ligne correspondante.
DATASETS: Dict[str, str] = {
    "aides.csv": "https://data.aides-entreprises.fr/files/aides.csv",
    "projets.csv": "https://data.aides-entreprises.fr/files/projets.csv",
    "profils.csv": "https://data.aides-entreprises.fr/files/profils.csv",
    "natures.csv": "https://data.aides-entreprises.fr/files/natures.csv",
    "domaines.csv": "https://data.aides-entreprises.fr/files/domaines.csv",
    "financeurs.csv": "https://data.aides-entreprises.fr/files/financeurs.csv",
    "niveaux.csv": "https://data.aides-entreprises.fr/files/niveaux.csv",
    "contacts.csv": "https://data.aides-entreprises.fr/files/contacts.csv",
    "territoires.csv": "https://data.aides-entreprises.fr/files/territoires.csv",
    "groupement_territoire.csv": "https://data.aides-entreprises.fr/files/groupement_territoire.csv",
    "contacts.csv": "https://data.aides-entreprises.fr/files/contacts.csv",
}


def download_file(url: str, dest: str) -> bool:
    """Télécharge un fichier depuis une URL et l'enregistre sous ``dest``.

    Retourne True en cas de succès, False sinon.  Si le téléchargement
    échoue, la fonction ne lève pas d'exception et laisse le fichier
    éventuellement existant intact.

    Certains fichiers du portail aides‑entreprises nécessitent une
    authentification ou un téléchargement manuel (par exemple
    territorires.csv). Dans ce cas, la fonction échoue silencieusement.
    """
    try:
        # Ne télécharge pas si le fichier existe déjà
        if os.path.exists(dest):
            return True

        # Tentative de téléchargement avec un User‑Agent de navigateur.
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            "Referer": "https://data.aides-entreprises.fr/stock",
        }
        with requests.get(url, headers=headers, timeout=30) as r:
            if r.status_code == 200 and r.content:
                with open(dest, "wb") as f:
                    f.write(r.content)
                return True
            else:
                return False
    except Exception:
        return False


def parse_list_field(value: str) -> List[str]:
    """Convertit une chaîne de valeurs séparées par des virgules en liste.

    Les identifiants sont généralement séparés par des virgules et parfois
    par des espaces.  La fonction ignore les valeurs vides et renvoie
    toujours une liste (éventuellement vide).
    """
    if pd.isna(value) or str(value).strip() == "":
        return []
    # Sépare sur les virgules et retire les espaces superflus
    return [item.strip() for item in str(value).split(",") if item.strip()]


def load_reference(filename: str, id_col: str, label_col: str) -> Dict[str, str]:
    """Charge un fichier de référence CSV et renvoie un dictionnaire id→libellé.

    ``id_col`` est le nom de la colonne d'identifiant, ``label_col`` le
    libellé lisible pour l'utilisateur.  Si le fichier n'existe pas ou que
    ses colonnes sont différentes, la fonction retourne un dictionnaire vide.
    """
    path = os.path.join(os.getcwd(), filename)
    if not os.path.exists(path):
        return {}
    try:
        ref = pd.read_csv(path, sep=";", encoding="latin-1", dtype=str)
        if id_col in ref.columns and label_col in ref.columns:
            return ref.set_index(id_col)[label_col].to_dict()
        else:
            # Si les colonnes ne correspondent pas, on retourne un dict vide
            return {}
    except Exception:
        return {}

def load_contacts(filename: str) -> Dict[str, str]:
    """Charge le fichier contacts.csv en cherchant un libellé pertinent.

    La table contacts peut contenir plusieurs colonnes (nom, structure,
    téléphone, email…).  On sélectionne en priorité ``contact_nom`` puis
    ``contact_structure``, sinon la première colonne textuelle disponible.
    ``id_contact`` doit être présent.  Si aucune colonne ne convient ou si
    le fichier est absent, retourne un dictionnaire vide.
    """
    path = os.path.join(os.getcwd(), filename)
    if not os.path.exists(path):
        return {}
    try:
        df = pd.read_csv(path, sep=";", encoding="latin-1", dtype=str)
        if "id_contact" not in df.columns:
            return {}
        # Liste des colonnes candidates pour un libellé contact
        candidates = [
            "contact_nom",
            "contact_structure",
            "contact_email",
            "contact_telephone",
        ]
        label_col = None
        for col in candidates:
            if col in df.columns:
                label_col = col
                break
        # À défaut, on cherche la première colonne autre que id_contact
        if label_col is None:
            for col in df.columns:
                if col != "id_contact":
                    label_col = col
                    break
        if label_col is None:
            return {}
        return df.set_index("id_contact")[label_col].to_dict()
    except Exception:
        return {}


def map_ids(id_list: List[str], mapping: Dict[str, str]) -> List[str]:
    """Remplace chaque identifiant par son libellé si présent dans ``mapping``.

    Si un identifiant n'est pas présent dans le dictionnaire, il est
    conservé tel quel.  Cette fonction renvoie une nouvelle liste.
    """
    return [mapping.get(str(item), str(item)) for item in id_list]

REFERENCE_SCHEMAS = {
    "projets.csv": ("id_proj", "proj_libelle"),
    "profils.csv": ("id_tut", "tut_libelle"),
    "natures.csv": ("id_typ", "typ_libelle"),
    "domaines.csv": ("id_domaine", "nom_domaine"),
    "financeurs.csv": ("id_org", "org_nom"),
    "contacts.csv": ("id_cnt", "cnt_nom"),
    "territoires.csv": ("id_ter", "ter_libelle"),
}

def load_reference_smart(filename: str) -> Dict[str, str]:
    path = os.path.join(os.getcwd(), filename)
    if not os.path.exists(path):
        return {}
    try:
        id_col, label_col = REFERENCE_SCHEMAS.get(filename, (None, None))
        if not id_col or not label_col:
            return {}
        ref = pd.read_csv(path, sep=";", encoding="latin-1", dtype=str)
        if id_col in ref.columns and label_col in ref.columns:
            return ref.set_index(id_col)[label_col].to_dict()
        return {}
    except Exception:
        return {}

def prepare_data() -> pd.DataFrame:
    # Charger aides.csv
    df = pd.read_csv("aides.csv", sep=";", encoding="latin-1", dtype=str)

    # Colonnes listes → listes Python
    for col in ["projets", "profils", "natures", "financeurs", "territoires", "contacts"]:
        if col in df.columns:
            df[f"{col}_list"] = df[col].apply(parse_list_field)

    # Charger mappings de tous les fichiers de référence
    refs = {key: load_reference_smart(key) for key in REFERENCE_SCHEMAS.keys()}

    # Appliquer les mappings
    df["projets_names"] = df["projets_list"].apply(lambda x: map_ids(x, refs["projets.csv"]))
    df["profils_names"] = df["profils_list"].apply(lambda x: map_ids(x, refs["profils.csv"]))
    df["natures_names"] = df["natures_list"].apply(lambda x: map_ids(x, refs["natures.csv"]))
    df["financeurs_names"] = df["financeurs_list"].apply(lambda x: map_ids(x, refs["financeurs.csv"]))
    df["territoires_names"] = df["territoires_list"].apply(lambda x: map_ids(x, refs["territoires.csv"]))
    df["contacts_names"] = df["contacts_list"].apply(lambda x: map_ids(x, refs["contacts.csv"]))

    # Remplacement du domaine
    df["id_domaine_name"] = df["id_domaine"].map(lambda x: refs["domaines.csv"].get(str(x), str(x)))

    return df


###############################################################################
# Construction de l'application Streamlit
###############################################################################

def main():
    """
    Fonction principale de l'application Streamlit.  Toutes les importations de
    ``streamlit`` sont réalisées à l'intérieur de cette fonction afin que les
    autres fonctions (et notamment les tests unitaires) puissent être
    exécutées sans dépendance à ce module.
    """
    import streamlit as st  # import local pour éviter l'erreur si streamlit n'est pas installé

    st.set_page_config(page_title="Aides aux entreprises", layout="wide")
    st.title("Plateforme des aides aux entreprises")
    st.write(
        "Explorez et filtrez les dispositifs d'aide en fonction de vos critères "
        "(domaine, type d'aide, projet, profil, territoires, etc.). Les données "
        "proviennent de la base open data du portail aides‑entreprises."
    )

    with st.spinner("Chargement des données…"):
        df = prepare_data()

    # Filtres de base
    st.sidebar.header("Filtres")

    # Domaine
    domaines_disponibles = sorted(df["id_domaine_name"].dropna().unique())
    selected_domaines = st.sidebar.multiselect(
        "Domaine", options=domaines_disponibles, default=[]
    )
    filtered = df.copy()
    if selected_domaines:
        filtered = filtered[filtered["id_domaine_name"].isin(selected_domaines)]

    # Type d'aide / natures
    all_natures = sorted(
        {n for sublist in filtered["natures_names"] for n in sublist}
    )
    selected_natures = st.sidebar.multiselect(
        "Type d'aide", options=all_natures, default=[]
    )
    if selected_natures:
        filtered = filtered[
            filtered["natures_names"].apply(
                lambda lst: any(nat in lst for nat in selected_natures)
            )
        ]

    # Projet
    all_projets = sorted(
        {p for sublist in filtered["projets_names"] for p in sublist}
    )
    selected_projets = st.sidebar.multiselect(
        "Catégorie de projet", options=all_projets, default=[]
    )
    if selected_projets:
        filtered = filtered[
            filtered["projets_names"].apply(
                lambda lst: any(p in lst for p in selected_projets)
            )
        ]

    # Profil
    all_profils = sorted(
        {p for sublist in filtered["profils_names"] for p in sublist}
    )
    selected_profils = st.sidebar.multiselect(
        "Profil de l'entreprise", options=all_profils, default=[]
    )
    if selected_profils:
        filtered = filtered[
            filtered["profils_names"].apply(
                lambda lst: any(p in lst for p in selected_profils)
            )
        ]

    # Territoires : on affiche un filtre même si seuls des identifiants sont
    # disponibles.  Les utilisateurs peuvent sélectionner un ou plusieurs
    # territoires (nom ou identifiant).
    all_territoires = sorted(
        {t for sublist in filtered["territoires_names"] for t in sublist}
    )
    selected_territoires = st.sidebar.multiselect(
        "Territoire", options=all_territoires, default=[]
    )
    if selected_territoires:
        filtered = filtered[
            filtered["territoires_names"].apply(
                lambda lst: any(t in lst for t in selected_territoires)
            )
        ]

    # Filtres sur publics cibles
    st.sidebar.subheader("Publics spécifiques")
    if st.sidebar.checkbox("Handicapés"):
        filtered = filtered[filtered["handicapes"].astype(str) == "True"]
    if st.sidebar.checkbox("Femmes"):
        filtered = filtered[filtered["femmes"].astype(str) == "True"]
    if st.sidebar.checkbox("Seniors"):
        filtered = filtered[filtered["seniors"].astype(str) == "True"]
    if st.sidebar.checkbox("Jeunes"):
        filtered = filtered[filtered["jeunes"].astype(str) == "True"]

    # Tri par date de validation (facultatif)
    sort_by_date = st.sidebar.checkbox(
        "Trier par date de validation décroissante", value=False
    )
    if sort_by_date and "aid_validation" in filtered.columns:
        # La colonne aid_validation est un timestamp ou un entier (AAAAMMJJ)
        # On convertit en datetime pour le tri
        def parse_date(val):
            try:
                return pd.to_datetime(str(val), format="%Y%m%d")
            except Exception:
                return pd.NaT
        filtered = filtered.copy()
        filtered["validation_dt"] = filtered["aid_validation"].apply(parse_date)
        filtered = filtered.sort_values("validation_dt", ascending=False)

    # Affichage du nombre d'aides trouvées
    st.success(f"{len(filtered)} aides trouvées")

    # Sélection des colonnes à afficher
    display_cols = [
        "id_aid",
        "aid_nom",
        "aid_objet",
        "aid_montant",
        "aid_conditions",
        "aid_benef",
        "id_domaine_name",
        "natures_names",
        "projets_names",
        "profils_names",
        "financeurs_names",
        "territoires_names",
        "contacts_names",
    ]
    # Certaines colonnes peuvent ne pas exister selon les fichiers disponibles
    display_cols = [c for c in display_cols if c in filtered.columns]
    st.dataframe(filtered[display_cols])


if __name__ == "__main__":
    # L'import de streamlit est effectué dans main()
    main()