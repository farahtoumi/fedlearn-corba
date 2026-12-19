# FedLearn CORBA

Apprentissage fédéré distribué pour l'aide au diagnostic du cancer du sein, avec **CORBA** entre des hôpitaux écrits en **Java (Windows)** et un agrégateur écrit en **Python (VM Ubuntu)**.

Projet du module *Systèmes d'Informations Distribués*, ISITCom Sousse, 2025-2026, réalisé par **Farah Toumi**.

![Architecture](docs/figures/architecture.png)

## L'idée

Pour apprendre à reconnaître un cancer, une IA a besoin de beaucoup de dossiers, mais un hôpital n'a pas le droit de partager ceux de ses patientes (loi organique 2004-63, RGPD). Avec l'apprentissage fédéré, **le modèle voyage et les données restent sur place** :

1. l'agrégateur envoie le modèle commun (31 nombres : 30 poids et un biais) ;
2. chaque hôpital l'entraîne sur ses propres patientes (10 époques de descente de gradient) ;
3. il renvoie seulement les 31 nombres, jamais un dossier ;
4. l'agrégateur fait la moyenne pondérée par le nombre de patientes (FedAvg), évalue le modèle et recommence.

CORBA assure toute la communication : un seul contrat IDL est compilé en Java (`idlj`) et en Python (`omniidl`).

## Contenu du dépôt

```
idl/fedlearn.idl            contrat CORBA (Aggregator, ClientCallback, ModelUpdate...)
serveur/aggregator.py       agrégateur FedAvg, tolérance aux pannes, service de diagnostic
serveur/data/test.csv       143 patientes de test (jamais vues pendant l'entraînement)
client/FedClient.java       hôpital : entraînement local + callback
client/PosteMedecin.java    interface Swing du médecin
client/data/                données locales de Tunis (306) et Sousse (120), 30 nouvelles patientes
hello/                      étape 1 : premier appel CORBA Java -> Python
outils/                     recréation du jeu de test, reproduction des résultats (baseline.py), schéma d'architecture
docs/figures/               architecture et résultats
```

## Données

Jeu public *Breast Cancer Wisconsin (Diagnostic)* : 569 patientes, 30 mesures calculées sur les noyaux des cellules prélevées par ponction à l'aiguille fine. L'étiquette (1 = malin, 0 = bénin) est le **vrai diagnostic médical**, pas la sortie d'un autre modèle.

| Partie | Patientes | Malignes | Où |
|---|---|---|---|
| Hôpital de Tunis | 306 | 149 | Windows, `client/data/hopital_tunis.csv` |
| Hôpital de Sousse | 120 | 10 | Windows, `client/data/hopital_sousse.csv` |
| Test | 143 | 53 | VM, `serveur/data/test.csv` |

Les données sont **non-IID** : Sousse a très peu de cancers. Les mesures sont standardisées (score z). `outils/preparer_test.py` recrée le jeu de test.

## Installation

**VM Ubuntu (serveur)** : omniORBpy n'est pas dans les paquets Ubuntu, on passe par conda-forge.
```bash
conda create -n corba -c conda-forge python=3.12 omniorbpy omniorb numpy
conda activate corba
cd serveur
omniidl -bpython ../idl/fedlearn.idl        # génère FedLearn/ et FedLearn__POA/
```

**Windows (clients)** : il faut **Java 8**, car CORBA a été retiré de Java à partir de la version 11.
```powershell
cd client
idlj -fall ..\idl\fedlearn.idl                # génère le paquet FedLearn/
javac *.java FedLearn\*.java
```

Réseau utilisé : VirtualBox, carte « réseau privé hôte ». Windows = `192.168.56.1`, VM = `192.168.56.101`. L'adresse de Windows est écrite dans `FedClient.java` (`ORBServerHost`) : la changer si besoin.

## Lancement

Ordre à respecter : **omniNames → agrégateur → Tunis → Sousse → poste médecin**.

```bash
# VM, terminal 1 : service de nommage (port 2809)
omniNames -start 2809 -logdir ~/omnilog          # les fois suivantes : omniNames -logdir ~/omnilog

# VM, terminal 2 : agrégateur (port 5004)
cd serveur
FL_CLIENTS=2 FL_MIN=1 FL_TIMEOUT=15 FL_ROUNDS=20 python aggregator.py \
  -ORBInitRef NameService=corbaname::192.168.56.101:2809 \
  -ORBendPoint giop:tcp:192.168.56.101:5004
```

```powershell
# Windows : les deux hôpitaux (ports 6001 et 6002, pour les callbacks)
cd client
java "-Djava.util.logging.config.file=quiet.properties" FedClient 192.168.56.101 Hopital_Tunis 6001 data\hopital_tunis.csv
java "-Djava.util.logging.config.file=quiet.properties" FedClient 192.168.56.101 Hopital_Sousse 6002 data\hopital_sousse.csv

# Windows : poste médecin
java PosteMedecin 192.168.56.101
```

| Variable | Rôle | Défaut |
|---|---|---|
| `FL_CLIENTS` | hôpitaux attendus avant de démarrer | 2 |
| `FL_MIN` | quorum : réponses minimales pour agréger un tour | 1 |
| `FL_TIMEOUT` | délai d'un tour avant de vérifier les absents (s) | 15 |
| `FL_ROUNDS` | nombre de tours | 20 |

Pour repartir de zéro, supprimer `serveur/model.npy` et `serveur/model_state.json`.

## Ce que montre le projet

- **Interopérabilité** : Java/Windows et Python/Linux avec un seul IDL (marshalling CDR, IIOP).
- **Modes de communication** : appels synchrones (`register`, `getGlobalModel`, `submitUpdate`, `predict`, `ping`), callbacks `oneway` (`roundFinished`, `trainingFinished`), paramètre `out`, exceptions IDL levées en Python et attrapées en Java.
- **Callbacks au lieu du polling** : la VM prévient les hôpitaux, au lieu que chacun demande toutes les 0,5 s.
- **Tolérance aux pannes** : délai par tour, heartbeat (`ping`), quorum, réintégration d'un hôpital qui revient, sauvegarde du modèle à chaque tour et reprise après un arrêt de l'agrégateur (POA persistant : même référence d'objet après redémarrage).
- **Données évolutives** : un hôpital relit son fichier à chaque tour (essai : copier les lignes de `nouveaux_sousse.csv` à la fin de `hopital_sousse.csv`, Sousse passe de 120 à 150 patientes ; `hopital_sousse_original.csv` permet de revenir en arrière).
- **Service de diagnostic** : `getTestPatient` + `predict`, environ 0,7 ms par appel.

## Résultats

![Comparaison](docs/figures/comparaison.png)

| Modèle (143 patientes de test, 10 tours) | Précision (accuracy) | Sensibilité | Cancers détectés |
|---|---|---|---|
| Sousse seul | 0,944 | 0,849 | 45 / 53 |
| Tunis seul | 0,979 | 0,962 | 51 / 53 |
| **Fédéré (CORBA)** | **0,979** | **0,943** | **50 / 53** |
| Centralisé (toutes les données réunies) | 0,979 | 0,943 | 50 / 53 |

Les modèles de référence utilisent le même algorithme et le même nombre total d'époques (10 tours × 10 époques). Ces quatre lignes se reproduisent sans CORBA ni VM :

```bash
python outils/baseline.py        # 10 tours ; python outils/baseline.py 20 pour 20 tours
```

Le modèle fédéré fait aussi bien que le modèle centralisé sans qu'aucun dossier ne quitte son hôpital. C'est Sousse qui y gagne le plus : 50 cancers détectés sur 53 au lieu de 45. Tunis, qui a déjà assez de données, n'y gagne rien (l'écart de 51 à 50 cancers correspond à une seule patiente et n'est pas significatif sur 143) : l'apprentissage fédéré profite surtout au petit hôpital. Avant tout apprentissage, la précision n'est que de 0,371, et elle dépasse 0,98 dès le deuxième tour. Selon le nombre de tours, la précision finale varie entre 0,972 et 0,986.

![Courbe](docs/figures/courbe_tours.png)

Zone rouge : tours agrégés avec un seul hôpital. Dans cet essai, Sousse a été arrêté au tour 6 et n'a pas été relancé : le modèle converge donc vers celui de Tunis seul (sensibilité 0,962), ce qui explique l'écart avec la ligne « Fédéré » du tableau.

## Limites et perspectives

- IIOP n'est pas chiffré : il faudrait TLS et une authentification des clients.
- Les poids peuvent révéler des informations statistiques : confidentialité différentielle ou agrégation sécurisée.
- L'agrégateur est un point de défaillance unique : le répliquer.
- Modèle simple (régression logistique) : passer à des images médicales et à des modèles plus riches.
- Normalisation calculée une seule fois sur toutes les données d'entraînement : en situation réelle, elle devrait être convenue entre hôpitaux ou calculée de manière fédérée.
- Petit jeu de test (143 patientes) : un écart d'une ou deux patientes n'est pas significatif.
- Répartition entre hôpitaux simulée à partir d'un seul jeu de données public.

---

*English summary — Federated learning for breast-cancer diagnosis across two simulated hospitals, with CORBA between Java/Windows clients and a Python/Linux aggregator (one shared IDL). Logistic regression trained locally by gradient descent, FedAvg aggregation, non-IID data (Breast Cancer Wisconsin). The federated model matches the centralized one (accuracy 0.979, sensitivity 0.943 on 143 test patients) without sharing any patient record, and lets the small hospital detect 50 of 53 cancers instead of 45. Fault tolerance: per-round timeout, heartbeat, quorum, client reintegration, checkpointing and restart with a persistent POA. Results are reproducible without CORBA with `outils/baseline.py`.*
