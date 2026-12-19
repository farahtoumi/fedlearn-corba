#!/usr/bin/env python3
"""
FedLearn CORBA - agregateur federe (serveur Python, VM Ubuntu).

Role :
  - s'enregistre dans le service de nommage sous le nom "Aggregator" ;
  - inscrit les hopitaux (register) et garde la reference de leur callback ;
  - a chaque tour : recoit les poids (submitUpdate), fait la moyenne FedAvg
    ponderee par le nombre de patients, evalue le modele sur le jeu de test,
    sauvegarde le modele et previent les hopitaux (roundFinished, oneway) ;
  - tolerance aux pannes : delai par tour, heartbeat (ping), quorum,
    reintegration d'un hopital qui revient, reprise sur sauvegarde ;
  - service de diagnostic pour le poste medecin (getTestPatient, predict).

Reglages par variables d'environnement :
  FL_CLIENTS  nombre d'hopitaux attendus pour demarrer   (defaut 2)
  FL_MIN      quorum : reponses minimales pour agreger    (defaut 1)
  FL_TIMEOUT  delai d'un tour avant de verifier les absents, en s (defaut 15)
  FL_ROUNDS   nombre de tours                             (defaut 20)
  FL_DATA     fichier de test                             (defaut data/test.csv)
  FL_CKPT     dossier de sauvegarde                       (defaut .)

Lancement (voir README) :
  python aggregator.py -ORBInitRef NameService=corbaname::192.168.56.101:2809 \
                       -ORBendPoint giop:tcp:192.168.56.101:5004
"""
import json
import os
import sys
import threading
import time

import numpy as np
from omniORB import CORBA, PortableServer
import omniORB
import CosNaming
import FedLearn
import FedLearn__POA

N_FEATURES = 30
N_CLIENTS = int(os.environ.get("FL_CLIENTS", 2))
QUORUM = int(os.environ.get("FL_MIN", 1))
TIMEOUT = float(os.environ.get("FL_TIMEOUT", 15))
ROUNDS = int(os.environ.get("FL_ROUNDS", 20))
DATA = os.environ.get("FL_DATA", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "test.csv"))
CKPT_DIR = os.environ.get("FL_CKPT", ".")
CKPT_W = os.path.join(CKPT_DIR, "model.npy")
CKPT_S = os.path.join(CKPT_DIR, "model_state.json")
RESULTS = os.path.join(CKPT_DIR, "results.csv")
CALL_TIMEOUT_MS = 3000          # un client bloque ne bloque jamais le serveur


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def sigmoid(z):
    return 1.0 / (1.0 + np.exp(-z))


class Client:
    def __init__(self, cid, name, cb):
        self.id, self.name, self.cb = cid, name, cb
        self.active = True


class AggregatorImpl(FedLearn__POA.Aggregator):

    def __init__(self, orb):
        self.orb = orb
        test = np.loadtxt(DATA, delimiter=",")
        self.Xtest, self.ytest = test[:, :N_FEATURES], test[:, N_FEATURES]
        self.lock = threading.RLock()
        self.clients = {}               # id -> Client
        self.updates = {}               # id -> (poids, nb patients)
        self.started = False
        self.finished = False
        self.w = np.zeros(N_FEATURES + 1)
        self.round = 1                  # tour en cours (le modele vient de round - 1 agregations)
        self.round_start = time.time()
        self.next_id = 1
        self.acc = self.evaluate(self.w)[0]
        if self.load_checkpoint():
            log(f"Reprise sur sauvegarde : modele du tour {self.round - 1} recharge, precision test {self.acc:.3f}")
        else:
            log(f"Modele initial : precision test {self.acc:.3f} (aucun apprentissage)")
        if not os.path.exists(RESULTS):
            with open(RESULTS, "w") as f:
                f.write("tour,participants,precision,sensibilite,perte\n")

    # ------------------------------------------------------------ outils
    def evaluate(self, w):
        p = sigmoid(self.Xtest @ w[:N_FEATURES] + w[N_FEATURES])
        pred = p >= 0.5
        acc = float(np.mean(pred == (self.ytest == 1)))
        sens = float(np.sum(pred & (self.ytest == 1)) / max(1, np.sum(self.ytest == 1)))
        eps = 1e-12
        loss = float(-np.mean(self.ytest * np.log(p + eps) + (1 - self.ytest) * np.log(1 - p + eps)))
        return acc, sens, loss

    def save_checkpoint(self):
        np.save(CKPT_W, self.w)
        with open(CKPT_S, "w") as f:
            json.dump({"round": self.round, "accuracy": self.acc, "finished": self.finished,
                       "next_id": self.next_id,
                       "clients": {str(c.id): {"name": c.name, "ior": self.orb.object_to_string(c.cb)}
                                   for c in self.clients.values()}}, f, indent=1)

    def load_checkpoint(self):
        if not (os.path.exists(CKPT_W) and os.path.exists(CKPT_S)):
            return False
        self.w = np.load(CKPT_W)
        with open(CKPT_S) as f:
            st = json.load(f)
        self.round, self.acc, self.finished = st["round"], st["accuracy"], st.get("finished", False)
        self.next_id = st.get("next_id", 1)
        for cid, c in st.get("clients", {}).items():     # les hopitaux deja inscrits sont retrouves
            cb = self.orb.string_to_object(c["ior"])._narrow(FedLearn.ClientCallback)
            omniORB.setClientCallTimeout(cb, CALL_TIMEOUT_MS)
            self.clients[int(cid)] = Client(int(cid), c["name"], cb)
        self.started = len(self.clients) >= N_CLIENTS
        self.round_start = time.time()
        return True

    def active_clients(self):
        return [c for c in self.clients.values() if c.active]

    def notify(self, fn):
        """Appelle chaque callback dans un thread : un client lent ne bloque personne."""
        for c in self.active_clients():
            threading.Thread(target=self._safe_call, args=(c, fn), daemon=True).start()

    def _safe_call(self, c, fn):
        for essai in range(3):                  # une connexion perimee peut echouer une fois
            try:
                fn(c.cb)
                return
            except CORBA.Exception as e:
                err = type(e).__name__
                time.sleep(0.5)
        log(f"   -> callback impossible vers {c.name} ({err})")

    # ------------------------------------------------------------ IDL
    def register(self, name, cb):
        omniORB.setClientCallTimeout(cb, CALL_TIMEOUT_MS)
        with self.lock:
            for c in self.clients.values():
                if c.name == name:                      # un hopital connu revient
                    c.cb, c.active = cb, True
                    log(f">>> {name} REINTEGRE au tour {self.round} (client {c.id})")
                    cid = c.id
                    break
            else:
                cid = self.next_id
                self.next_id += 1
                self.clients[cid] = Client(cid, name, cb)
                log(f"Client {cid} enregistre : {name} ({len(self.clients)}/{N_CLIENTS})")
            if not self.started and len(self.active_clients()) >= N_CLIENTS:
                self.started = True
                self.round_start = time.time()
                log(f"=== Debut de l'entrainement : {ROUNDS} tours, quorum {QUORUM}, delai {TIMEOUT:.0f} s ===")
            finished, acc = self.finished, self.acc
        if finished:                                    # entrainement deja termine : on le dit tout de suite
            threading.Thread(target=self._safe_call,
                             args=(self.clients[cid], lambda cb: cb.trainingFinished(ROUNDS, acc)),
                             daemon=True).start()
        return cid

    def getGlobalModel(self):
        with self.lock:
            return list(map(float, self.w)), self.round

    def submitUpdate(self, u):
        with self.lock:
            if u.clientId not in self.clients:
                raise FedLearn.UnknownClient(u.clientId)
            if self.finished:                           # trop tard : on lui redit que c'est fini
                acc, c = self.acc, self.clients[u.clientId]
                threading.Thread(target=self._safe_call,
                                 args=(c, lambda cb: cb.trainingFinished(ROUNDS, acc)), daemon=True).start()
                raise FedLearn.RoundClosed(self.round)
            if u.round != self.round:
                raise FedLearn.RoundClosed(self.round)
            c = self.clients[u.clientId]
            if not c.active:                            # il revient sans s'etre reinscrit
                c.active = True
                log(f">>> {c.name} REINTEGRE au tour {self.round} (client {c.id})")
            self.updates[u.clientId] = (np.array(u.weights), u.nbSamples)
            n_act = len(self.active_clients())
            log(f"Tour {self.round} : poids recus de {c.name} ({u.nbSamples} patients, "
                f"precision locale {u.localAccuracy:.3f}) [{len(self.updates)}/{n_act} actifs]")
            if self.started and len(self.updates) >= n_act and len(self.updates) >= QUORUM:
                self.aggregate("tous les clients actifs ont repondu")
            elif self.started and len(self.updates) >= n_act:
                log(f"   Quorum non atteint ({len(self.updates)}/{QUORUM}) : le tour {self.round} reste ouvert")

    def getStatus(self):
        with self.lock:
            etat = "termine" if self.finished else ("en cours" if self.started else "attente des clients")
            return (f"Tour {min(self.round, ROUNDS)}/{ROUNDS} ({etat}) | clients actifs "
                    f"{len(self.active_clients())}/{N_CLIENTS} | mises a jour recues {len(self.updates)} | "
                    f"precision test {self.acc:.3f}")

    def getTestSize(self):
        return len(self.ytest)

    def getTestPatient(self, pid):
        if pid < 0 or pid >= len(self.ytest):
            raise FedLearn.InvalidPatient(pid, len(self.ytest))
        return FedLearn.Patient(pid, list(map(float, self.Xtest[pid])), bool(self.ytest[pid] == 1))

    def predict(self, features):
        with self.lock:
            w, model_round = self.w.copy(), self.round - 1
        x = np.array(features)
        p = float(sigmoid(x @ w[:N_FEATURES] + w[N_FEATURES]))
        malin = p >= 0.5
        log(f"Diagnostic demande -> {'MALIN' if malin else 'BENIN'} ({100 * max(p, 1 - p):.1f} %), "
            f"modele du tour {model_round}")
        return FedLearn.Diagnosis(malin, max(p, 1 - p), model_round)

    # ------------------------------------------------------------ FedAvg
    def aggregate(self, reason):
        """Appele avec le verrou pris."""
        total = sum(n for _, n in self.updates.values())
        self.w = sum(w * n for w, n in self.updates.values()) / total
        names = [self.clients[i].name for i in self.updates]
        self.acc, sens, loss = self.evaluate(self.w)
        log(f"=== Tour {self.round} : FedAvg avec {len(names)} participant(s) {names} - {reason}")
        log(f"    precision GLOBALE (test) {self.acc:.3f} | sensibilite {sens:.3f} | perte {loss:.3f}")
        with open(RESULTS, "a") as f:
            f.write(f"{self.round},{len(names)},{self.acc:.4f},{sens:.4f},{loss:.4f}\n")
        self.updates = {}
        self.round += 1
        self.round_start = time.time()
        acc = self.acc
        if self.round > ROUNDS:
            self.finished = True
            self.save_checkpoint()
            log(f"Entrainement termine apres {ROUNDS} tours. Service de diagnostic disponible.")
            self.notify(lambda cb: cb.trainingFinished(ROUNDS, acc))
        else:
            self.save_checkpoint()
            new_round = self.round
            self.notify(lambda cb: cb.roundFinished(new_round, acc))

    # ------------------------------------------------------------ pannes
    def watchdog(self):
        """Toutes les secondes : si le tour depasse le delai, on verifie les absents."""
        while True:
            time.sleep(1)
            with self.lock:
                if not self.started or self.finished or time.time() - self.round_start < TIMEOUT:
                    continue
                absents = [c for c in self.active_clients() if c.id not in self.updates]
                rnd = self.round
                log(f"!! Tour {rnd} : delai de {TIMEOUT:.0f} s depasse, {len(self.updates)}/"
                    f"{len(self.active_clients())} mises a jour recues. Verification des absents...")
            for c in absents:                            # ping hors verrou : jusqu'a 3 s par client
                try:
                    c.cb.ping()
                    log(f"   {c.name} repond au ping : vivant mais en retard")
                except CORBA.Exception as e:
                    with self.lock:
                        c.active = False
                    log(f"!! PANNE detectee : {c.name} injoignable ({type(e).__name__}) -> retire des participants")
            with self.lock:
                if self.round != rnd or self.finished:
                    continue
                if len(self.updates) >= QUORUM and len(self.updates) >= 1:
                    self.aggregate(f"apres le delai de {TIMEOUT:.0f} s")
                else:
                    log(f"   Quorum non atteint ({len(self.updates)}/{QUORUM}) : le tour {self.round} reste ouvert")
                    self.round_start = time.time()


def main():
    orb = CORBA.ORB_init(sys.argv, CORBA.ORB_ID)
    root = orb.resolve_initial_references("RootPOA")
    # POA persistant + identifiant fixe : apres un redemarrage, l'objet garde la meme reference (IOR),
    # donc les hopitaux continuent sans se reconnecter
    policies = [root.create_lifespan_policy(PortableServer.PERSISTENT),
                root.create_id_assignment_policy(PortableServer.USER_ID)]
    poa = root.create_POA("FedLearnPOA", root._get_the_POAManager(), policies)
    servant = AggregatorImpl(orb)
    poa.activate_object_with_id(b"Aggregator", servant)
    ref = poa.id_to_reference(b"Aggregator")

    ns = orb.resolve_initial_references("NameService")._narrow(CosNaming.NamingContext)
    name = [CosNaming.NameComponent("Aggregator", "")]
    try:
        ns.bind(name, ref)
    except CosNaming.NamingContext.AlreadyBound:
        ns.rebind(name, ref)

    root._get_the_POAManager().activate()
    threading.Thread(target=servant.watchdog, daemon=True).start()
    if servant.clients and not servant.finished:   # reprise : on relance les hopitaux deja inscrits
        rnd, acc = servant.round, servant.acc
        servant.notify(lambda cb: cb.roundFinished(rnd, acc))
    log(f"Agregateur pret : {N_CLIENTS} clients pour demarrer, {ROUNDS} tours, "
        f"quorum {QUORUM}, delai {TIMEOUT:.0f} s, {len(servant.ytest)} patients de test")
    try:
        orb.run()
    except KeyboardInterrupt:
        log("Arret de l'agregateur (le modele est sauvegarde a chaque tour).")
        orb.shutdown(False)


if __name__ == "__main__":
    main()
