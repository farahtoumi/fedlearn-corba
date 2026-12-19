import org.omg.CORBA.ORB;
import org.omg.CORBA.IntHolder;
import org.omg.CosNaming.*;
import org.omg.PortableServer.*;
import FedLearn.*;
import java.io.File;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;

class CallbackImpl extends ClientCallbackPOA {
    final BlockingQueue<Integer> events = new LinkedBlockingQueue<Integer>();
    volatile boolean finished = false;

    public void roundFinished(int newRound, double globalAccuracy) {
        System.out.printf("[callback] Tour %d agrege, precision GLOBALE (test) %.3f%n", newRound - 1, globalAccuracy);
        events.add(newRound);
    }

    public void trainingFinished(int totalRounds, double finalAccuracy) {
        System.out.printf("[callback] Entrainement termine apres %d tours, precision finale %.3f%n", totalRounds, finalAccuracy);
        finished = true;
        events.add(-1);
    }

    public boolean ping() {
        System.out.println("[ping] le serveur verifie que je suis vivant -> je reponds");
        return true;
    }
}

public class FedClient {
    static final int LOCAL_EPOCHS = 10;
    static final double LR = 0.5;
    static final int MAX_RETRIES = 3;
    static double[][] X;
    static double[] y;
    static String dataPath;
    static long lastMod = -1, lastSize = -1;

    // Lit le CSV dans des tableaux temporaires : en cas d'erreur, les anciennes donnees sont gardees
    static void loadCsv(String path) throws Exception {
        List<String> lines = new ArrayList<String>(Files.readAllLines(Paths.get(path)));
        lines.removeIf(s -> s.trim().isEmpty());
        double[][] nx = new double[lines.size()][];
        double[] ny = new double[lines.size()];
        for (int i = 0; i < lines.size(); i++) {
            String[] parts = lines.get(i).trim().split(",");
            if (parts.length != 31) throw new IllegalArgumentException("ligne " + (i + 1) + " : 31 valeurs attendues");
            nx[i] = new double[30];
            for (int j = 0; j < 30; j++) nx[i][j] = Double.parseDouble(parts[j]);
            ny[i] = Double.parseDouble(parts[30]);
        }
        X = nx;
        y = ny;
    }

    // Recharge le fichier s'il a change depuis le dernier tour
    static void reloadIfChanged() {
        File f = new File(dataPath);
        if (f.lastModified() == lastMod && f.length() == lastSize) return;
        int before = X == null ? 0 : X.length;
        try {
            loadCsv(dataPath);
        } catch (Exception e) {
            System.out.println("[donnees] fichier illisible (" + e.getMessage() + "), anciennes donnees conservees");
            return;
        }
        lastMod = f.lastModified();
        lastSize = f.length();
        int mal = 0;
        for (double v : y) if (v == 1.0) mal++;
        if (before > 0)
            System.out.printf("[donnees] %s modifie : %d -> %d patients (dont %d malins)%n", dataPath, before, X.length, mal);
        else
            System.out.printf("[donnees] %d patients locaux charges (dont %d malins)%n", X.length, mal);
    }

    static double sigmoid(double z) { return 1.0 / (1.0 + Math.exp(-z)); }

    static double score(double[] w, double[] x) {
        double z = w[x.length];
        for (int j = 0; j < x.length; j++) z += w[j] * x[j];
        return z;
    }

    static double[] trainLocal(double[] w0) {
        double[] w = w0.clone();
        int n = X.length, d = X[0].length;
        for (int e = 0; e < LOCAL_EPOCHS; e++) {
            double[] grad = new double[d + 1];
            for (int i = 0; i < n; i++) {
                double err = sigmoid(score(w, X[i])) - y[i];
                for (int j = 0; j < d; j++) grad[j] += err * X[i][j];
                grad[d] += err;
            }
            for (int j = 0; j <= d; j++) w[j] -= LR * grad[j] / n;
        }
        return w;
    }

    static double accuracy(double[] w) {
        int ok = 0;
        for (int i = 0; i < X.length; i++)
            if ((sigmoid(score(w, X[i])) >= 0.5) == (y[i] == 1.0)) ok++;
        return (double) ok / X.length;
    }

    public static void main(String[] args) throws Exception {
        String vmIp = args[0], name = args[1];
        int port = Integer.parseInt(args[2]);
        dataPath = args[3];
        int delay = args.length > 4 ? Integer.parseInt(args[4]) : 2000;
        reloadIfChanged();
        if (X == null) { System.out.println("Impossible de lire " + dataPath); System.exit(1); }

        Properties props = new Properties();
        props.put("com.sun.CORBA.ORBServerHost", "192.168.56.1");
        props.put("com.sun.CORBA.ORBServerPort", String.valueOf(port));
        ORB orb = ORB.init(new String[0], props);

        POA rootPoa = POAHelper.narrow(orb.resolve_initial_references("RootPOA"));
        rootPoa.the_POAManager().activate();
        CallbackImpl cbImpl = new CallbackImpl();
        ClientCallback cb = ClientCallbackHelper.narrow(rootPoa.servant_to_reference(cbImpl));

        NamingContextExt ns = NamingContextExtHelper.narrow(
            orb.string_to_object("corbaloc::" + vmIp + ":2809/NameService"));
        Aggregator agg = AggregatorHelper.narrow(ns.resolve_str("Aggregator"));

        int id = agg.register(name, cb);
        System.out.println(name + " inscrit (id " + id + "). Les donnees ne quittent pas cette machine.");

        int failures = 0;
        while (!cbImpl.finished) {
            try {
                reloadIfChanged();                       // nouvelles patientes prises en compte a chaque tour
                IntHolder roundH = new IntHolder();
                double[] w = agg.getGlobalModel(roundH);
                int round = roundH.value;

                double[] local = trainLocal(w);
                double acc = accuracy(local);
                Thread.sleep(delay);
                if (cbImpl.finished) break;

                try {
                    agg.submitUpdate(new ModelUpdate(id, round, local, X.length, acc));
                    System.out.printf("Tour %d : %d patients, precision locale %.3f -> poids envoyes%n", round, X.length, acc);
                } catch (RoundClosed e) {
                    if (cbImpl.finished) break;
                    System.out.println("Tour " + round + " deja clos, on rejoint le tour " + e.currentRound);
                    cbImpl.events.clear();
                    continue;
                }
                failures = 0;
                int ev = cbImpl.events.take();
                if (ev < 0) break;
            } catch (org.omg.CORBA.COMM_FAILURE | org.omg.CORBA.TRANSIENT e) {
                failures++;
                System.out.println("[panne] agregateur injoignable (" + e.getClass().getSimpleName()
                                   + "), tentative " + failures + "/" + MAX_RETRIES);
                if (failures >= MAX_RETRIES) {
                    System.out.println("Agregateur hors service : arret propre du client.");
                    System.exit(1);
                }
                Thread.sleep(5000);
            }
        }
        System.out.println("Fin de l'entrainement pour " + name + ".");
        orb.shutdown(false);
        System.exit(0);
    }
}
