import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Circle

for f in fm.findSystemFonts():
    if "Poppins" in f:
        fm.fontManager.addfont(f)
plt.rcParams["font.family"] = ["Poppins", "DejaVu Sans"]

BG = "#f6f7f6"; INK = "#1e1b2e"; MUTED = "#555555"
VIO = "#54478c"; TEAL = "#3fa4b4"; GREEN = "#3ac890"; LIME = "#89e041"; ORANGE = "#f39f4d"; DARK = "#332b56"

fig = plt.figure(figsize=(19.2, 10.8), dpi=150)
ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, 192); ax.set_ylim(0, 108); ax.axis("off")
fig.patch.set_facecolor(BG)

def box(x, y, w, h, fc="white", ec="none", lw=0, r=2.2, z=1, alpha=1):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={r}",
                                fc=fc, ec=ec, lw=lw, zorder=z, alpha=alpha))

def card(x, y, w, h, color, title, lines, tsize=15, lsize=11.5):
    box(x + 0.4, y - 0.5, w, h, fc="#00000012", z=2)            # ombre
    box(x, y, w, h, fc="white", z=3)
    box(x, y, 1.6, h, fc=color, r=0.8, z=4)                       # bande couleur
    ax.text(x + 3.5, y + h - 2.6, title, fontsize=tsize, weight="bold", color=INK, va="top", zorder=5)
    for i, l in enumerate(lines):
        ax.text(x + 3.5, y + h - 7.6 - i * 3.6, l, fontsize=lsize, color=MUTED, va="top", zorder=5)

def num(x, y, n, color):
    ax.add_patch(Circle((x, y), 2.1, fc=color, ec="white", lw=2.5, zorder=8))
    ax.text(x, y - 0.1, str(n), fontsize=13, weight="bold", color="white" if color not in (LIME, ORANGE) else INK,
            ha="center", va="center", zorder=9)

def arrow(x1, y1, x2, y2, color, n=None, label=None, lx=None, ly=None, style="-|>", ls="-", rad=0.0):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle=style, mutation_scale=22, lw=2.6,
                                 color=color, linestyle=ls, zorder=6, connectionstyle=f"arc3,rad={rad}"))
    if label:
        ax.text(lx if lx is not None else (x1 + x2) / 2, (ly if ly is not None else y1) + 1.6, label,
                fontsize=11.5, color=INK, ha="center", va="bottom", zorder=7,
                bbox=dict(boxstyle="round,pad=0.25", fc=BG, ec="none"))
    if n is not None:
        num(x1 + (2.8 if x2 > x1 else -2.8), y1, n, color)

# --- Titre ---
ax.text(96, 103, "Architecture générale de FedLearn CORBA", fontsize=30, weight="bold", color=INK, ha="center", va="center")
ax.text(96, 97.8, "Apprentissage fédéré pour le diagnostic du cancer du sein — les données ne quittent jamais l'hôpital",
        fontsize=14, color=MUTED, ha="center", va="center")

# --- Zones ---
box(4, 6, 60, 85, fc="#e9e7f1", z=0)
ax.text(7, 88, "MACHINE WINDOWS  ·  côté hôpitaux (Java 8 + ORB)", fontsize=12.5, weight="bold", color=VIO, va="center")
box(128, 6, 60, 85, fc="#e3f1f3", z=0)
ax.text(131, 88, "VM UBUNTU  ·  192.168.56.101 (Python + omniORBpy)", fontsize=12.5, weight="bold", color="#2c7f8c", va="center")

# bande réseau
box(66, 6, 60, 85, fc="#ffffff", z=0, alpha=0.55)
ax.text(96, 88, "RÉSEAU PRIVÉ HÔTE  ·  IIOP / GIOP sur TCP", fontsize=12.5, weight="bold", color=DARK, ha="center", va="center")
ax.text(96, 84.2, "souche Java  →  marshalling CDR  →  squelette Python", fontsize=11, color=MUTED, ha="center", va="center")

# --- Cartes gauche ---
card(7, 57, 54, 25, VIO, "Hôpital de Tunis — FedClient",
     ["306 patientes (CSV local, jamais envoyé)", "Souche Java générée par idlj", "Servant de callback activé par le POA",
      "⑤ Entraînement local : 10 époques"])
card(7, 30, 54, 22, TEAL, "Hôpital de Sousse — FedClient",
     ["120 patientes, seulement 10 malignes", "Même code, autres données (non-IID)", "⑤ Entraînement local : 10 époques"])
card(7, 9, 54, 16, ORANGE, "Poste médecin (Swing)",
     ["Choisit une patiente de test", "Affiche : bénin / malin + probabilité"])

# --- Cartes droite ---
card(131, 66, 54, 16, DARK, "omniNames — port 2809",
     ["Service de nommage CORBA", "« Aggregator »  →  IOR de l'objet"])
card(131, 9, 54, 52, GREEN, "Agrégateur — aggregator.py",
     ["Servant Python + squelette omniidl", "Gère les tours (20) et les clients",
      "⑦ FedAvg pondéré : Tunis 72 % · Sousse 28 %", "⑦ Évaluation sur 143 patientes de test",
      "⑦ Sauvegarde model.npy + model_state.json", "Pannes : délai 15 s, ping, quorum",
      "", "Résultat : 97,9 % de précision", "94,3 % de sensibilité"])

# ① bind (interne VM)
arrow(150, 61.5, 150, 65.5, DARK, style="-|>")
num(146, 63.5, 1, DARK)
ax.text(153, 63.5, "bind(\"Aggregator\")", fontsize=11, color=INK, va="center", zorder=7)

# flèches réseau
arrow(61, 77, 131, 77, DARK, n=2, label="resolve(\"Aggregator\")  →  IOR", ly=77)
arrow(61, 60, 131, 60, VIO, n=3, label="register(nom, callback)  →  id", ly=60)
arrow(131, 57.6, 61, 57.6, TEAL, n=4, label="getGlobalModel(out round)  →  31 poids", ly=52.6)
arrow(61, 45, 131, 45, GREEN, n=6, label="submitUpdate(ModelUpdate)  ·  marshalling CDR", ly=45)
arrow(131, 36, 61, 36, LIME, n=8, label="roundFinished()  ·  callback oneway", ly=36, ls="--")
arrow(61, 17, 131, 17, ORANGE, n=9, label="getTestPatient() + predict()  →  bénin / malin", ly=17)

# boucle
ax.text(96, 24.5, "④ → ⑤ → ⑥ → ⑦ → ⑧   répété à chaque tour", fontsize=12, weight="bold", color=VIO, ha="center", va="center",
        bbox=dict(boxstyle="round,pad=0.5", fc="white", ec=VIO, lw=1.5))

# --- Légende des étapes ---
steps = ["① L'agrégateur s'enregistre", "② Les hôpitaux le trouvent", "③ Inscription + callback",
         "④ Réception du modèle", "⑤ Entraînement local", "⑥ Envoi des poids",
         "⑦ FedAvg + évaluation", "⑧ Notification du tour", "⑨ Diagnostic"]
x0 = 4
for i, s in enumerate(steps):
    ax.text(x0 + i * 20.6, 2.6, s, fontsize=10.3, color=INK, va="center")

fig.savefig("../docs/figures/architecture.png", dpi=150, facecolor=BG)
print("ok")
