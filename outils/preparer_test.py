#!/usr/bin/env python3
"""
Recree serveur/data/test.csv (143 patientes de test) a partir du jeu public
Breast Cancer Wisconsin (Diagnostic), avec le meme decoupage que le projet :
  - train_test_split(test_size=0.25, random_state=42, stratify=y)
  - standardisation (score z) calculee sur les 426 patientes d'entrainement
  - derniere colonne : 1 = malin, 0 = benin (vrai diagnostic medical)
Les 426 patientes d'entrainement sont reparties entre Tunis (306) et Sousse (120)
dans client/data/.
"""
import os
import numpy as np
from sklearn.datasets import load_breast_cancer
from sklearn.model_selection import train_test_split

d = load_breast_cancer()
X, y = d.data, 1 - d.target                    # dans sklearn, 0 = malin : on inverse
Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.25, random_state=42, stratify=y)
mu, sd = Xtr.mean(axis=0), Xtr.std(axis=0)
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "serveur", "data", "test.csv")
np.savetxt(out, np.c_[(Xte - mu) / sd, yte], delimiter=",", fmt="%.6f")
print(f"{len(yte)} patientes de test ecrites dans {out} (dont {int(yte.sum())} malignes)")
