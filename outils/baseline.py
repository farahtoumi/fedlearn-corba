#!/usr/bin/env python3
"""
Reproduit, sans CORBA, les resultats de reference du projet sur les 143 patientes de test :
  - Sousse seul, Tunis seul, centralise (toutes les donnees d'entrainement reunies) ;
  - federe simule : meme protocole que FedClient.java + aggregator.py
    (regression logistique, descente de gradient, 10 epoques locales par tour,
     pas 0,5, FedAvg pondere par le nombre de patientes).
Les modeles de reference utilisent le meme algorithme et le meme nombre total
d'epoques que le federe (tours x 10).

Usage : python outils/baseline.py [nombre_de_tours]   (defaut 10)
"""
import os
import sys
import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
LR, LOCAL_EPOCHS = 0.5, 10
ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 else 10


def load(path):
    d = np.loadtxt(path, delimiter=",")
    return d[:, :30], d[:, 30]


def sigmoid(z):
    return 1.0 / (1.0 + np.exp(-z))


def train(w, X, y, epochs):
    w = w.copy()
    for _ in range(epochs):                       # descente de gradient sur tout le lot, comme en Java
        err = sigmoid(X @ w[:30] + w[30]) - y
        w[:30] -= LR * (X.T @ err) / len(y)
        w[30] -= LR * err.sum() / len(y)
    return w


def evaluate(w, X, y):
    pred = sigmoid(X @ w[:30] + w[30]) >= 0.5
    acc = np.mean(pred == (y == 1))
    found = int(np.sum(pred & (y == 1)))
    return acc, found / int(y.sum()), found


Xs, ys = load(os.path.join(ROOT, "client", "data", "hopital_sousse_original.csv"))
Xt, yt = load(os.path.join(ROOT, "client", "data", "hopital_tunis.csv"))
Xte, yte = load(os.path.join(ROOT, "serveur", "data", "test.csv"))
w0 = np.zeros(31)
epochs = ROUNDS * LOCAL_EPOCHS

models = {
    "Sousse seul": train(w0, Xs, ys, epochs),
    "Tunis seul": train(w0, Xt, yt, epochs),
    "Centralise": train(w0, np.vstack([Xt, Xs]), np.r_[yt, ys], epochs),
}
w = w0
for _ in range(ROUNDS):                           # FedAvg pondere par le nombre de patientes
    ws, wt = train(w, Xs, ys, LOCAL_EPOCHS), train(w, Xt, yt, LOCAL_EPOCHS)
    w = (ws * len(ys) + wt * len(yt)) / (len(ys) + len(yt))
models["Federe (simule)"] = w

print(f"{len(yte)} patientes de test, {int(yte.sum())} cancers, {ROUNDS} tours x {LOCAL_EPOCHS} epoques")
print(f"{'Modele':<18}{'Precision':>10}{'Sensibilite':>13}{'Cancers detectes':>18}")
for name, m in models.items():
    acc, sens, found = evaluate(m, Xte, yte)
    print(f"{name:<18}{acc:>10.3f}{sens:>13.3f}{found:>12d} / {int(yte.sum())}")
