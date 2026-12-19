import org.omg.CORBA.ORB;
import org.omg.CosNaming.*;
import FedLearn.*;
import javax.swing.*;
import javax.swing.border.*;
import java.awt.*;
import java.util.Random;
import java.util.concurrent.*;

public class PosteMedecin extends JFrame {
    static final String[] NOMS = {"Rayon moyen", "Texture moyenne", "Perimetre moyen", "Surface moyenne",
                                  "Lissage moyen", "Compacite moyenne", "Concavite moyenne", "Points concaves"};
    static final Color ROUGE_FOND = new Color(250, 215, 215), ROUGE = new Color(160, 20, 20);
    static final Color VERT_FOND  = new Color(210, 240, 215), VERT  = new Color(20, 110, 40);
    static final Color GRIS_FOND  = new Color(228, 228, 228);

    final Aggregator agg;
    final int n;
    final JSpinner spinner;
    final JLabel result = new JLabel("-", SwingConstants.CENTER);
    final JLabel truth  = new JLabel(" ", SwingConstants.CENTER);
    final JLabel status = new JLabel(" ");
    final JLabel score  = new JLabel("Diagnostics de la session : 0");
    final JLabel[] feat = new JLabel[NOMS.length];
    final DefaultListModel<String> history = new DefaultListModel<String>();
    int done = 0, correct = 0;

    PosteMedecin(Aggregator agg) {
        super("Poste medecin - diagnostic par le modele federe (CORBA)");
        this.agg = agg;
        this.n = agg.getTestSize();
        setDefaultCloseOperation(EXIT_ON_CLOSE);

        JPanel root = new JPanel(new BorderLayout(12, 12));
        root.setBorder(new EmptyBorder(14, 14, 14, 14));
        setContentPane(root);

        JLabel title = new JLabel("Diagnostic du cancer du sein - modele entraine par apprentissage federe");
        title.setFont(title.getFont().deriveFont(Font.BOLD, 17f));
        status.setFont(status.getFont().deriveFont(Font.BOLD, 13f));
        JPanel top = new JPanel(new GridLayout(2, 1, 0, 4));
        top.add(title);
        top.add(status);
        root.add(top, BorderLayout.NORTH);

        spinner = new JSpinner(new SpinnerNumberModel(42, 0, n - 1, 1));
        JButton bDiag = new JButton("Diagnostiquer");
        JButton bRand = new JButton("Patient au hasard");
        JButton bAll  = new JButton("Tester les " + n + " patients");
        JPanel left = new JPanel(new GridLayout(0, 1, 6, 6));
        left.setBorder(new TitledBorder("Patient de test"));
        left.add(new JLabel("Numero (0 a " + (n - 1) + ") :"));
        left.add(spinner);
        left.add(bDiag);
        left.add(bRand);
        left.add(new JSeparator());
        left.add(bAll);
        JPanel leftWrap = new JPanel(new BorderLayout());
        leftWrap.add(left, BorderLayout.NORTH);
        root.add(leftWrap, BorderLayout.WEST);

        result.setFont(result.getFont().deriveFont(Font.BOLD, 30f));
        result.setOpaque(true);
        result.setBackground(GRIS_FOND);
        result.setPreferredSize(new Dimension(500, 90));
        truth.setFont(truth.getFont().deriveFont(14f));
        JPanel resBox = new JPanel(new BorderLayout(4, 6));
        resBox.setBorder(new TitledBorder("Diagnostic du modele federe"));
        resBox.add(result, BorderLayout.CENTER);
        resBox.add(truth, BorderLayout.SOUTH);

        JPanel feats = new JPanel(new GridLayout(0, 2, 8, 2));
        feats.setBorder(new TitledBorder("Mesures principales (ecart a la moyenne, en ecarts-types)"));
        for (int i = 0; i < NOMS.length; i++) {
            feats.add(new JLabel(NOMS[i]));
            feat[i] = new JLabel("-");
            feats.add(feat[i]);
        }
        JPanel center = new JPanel(new BorderLayout(8, 8));
        center.add(resBox, BorderLayout.NORTH);
        center.add(feats, BorderLayout.CENTER);
        root.add(center, BorderLayout.CENTER);

        JScrollPane sp = new JScrollPane(new JList<String>(history));
        sp.setPreferredSize(new Dimension(0, 140));
        sp.setBorder(new TitledBorder("Historique de la session"));
        JPanel bottom = new JPanel(new BorderLayout(4, 4));
        bottom.add(sp, BorderLayout.CENTER);
        bottom.add(score, BorderLayout.SOUTH);
        root.add(bottom, BorderLayout.SOUTH);

        bDiag.addActionListener(e -> diagnose((Integer) spinner.getValue()));
        bRand.addActionListener(e -> {
            int id = new Random().nextInt(n);
            spinner.setValue(id);
            diagnose(id);
        });
        bAll.addActionListener(e -> testAll(bAll));

        // Etat de l'agregateur rafraichi toutes les 2 s, dans un thread a part (la fenetre ne se fige jamais)
        ScheduledExecutorService ses = Executors.newSingleThreadScheduledExecutor(r -> {
            Thread t = new Thread(r);
            t.setDaemon(true);
            return t;
        });
        ses.scheduleWithFixedDelay(this::pollStatus, 0, 2, TimeUnit.SECONDS);

        pack();
        setLocationRelativeTo(null);
    }

    void pollStatus() {
        String s;
        try {
            s = "Agregateur (VM 192.168.56.101) : " + agg.getStatus();
        } catch (org.omg.CORBA.SystemException e) {
            s = "Agregateur injoignable (" + e.getClass().getSimpleName() + ")";
        }
        final String txt = s;
        SwingUtilities.invokeLater(() -> status.setText(txt));
    }

    void handle(Throwable c) {
        String msg;
        if (c instanceof InvalidPatient)
            msg = "Patient inexistant : choisir un numero entre 0 et " + (((InvalidPatient) c).testSize - 1);
        else if (c instanceof org.omg.CORBA.SystemException)
            msg = "Agregateur injoignable (" + c.getClass().getSimpleName() + ").\nVerifier que le serveur tourne sur la VM.";
        else
            msg = "Erreur : " + c;
        JOptionPane.showMessageDialog(this, msg, "Erreur", JOptionPane.ERROR_MESSAGE);
    }

    void diagnose(final int id) {
        new SwingWorker<Object[], Void>() {
            protected Object[] doInBackground() throws Exception {
                Patient p = agg.getTestPatient(id);
                long t0 = System.nanoTime();
                Diagnosis d = agg.predict(p.features);
                long ms = (System.nanoTime() - t0) / 1000000;
                return new Object[] {p, d, ms};
            }
            protected void done() {
                try {
                    Object[] r = get();
                    show(id, (Patient) r[0], (Diagnosis) r[1], (Long) r[2]);
                } catch (ExecutionException ex) {
                    handle(ex.getCause());
                } catch (InterruptedException ex) { }
            }
        }.execute();
    }

    void show(int id, Patient p, Diagnosis d, long ms) {
        String pred = d.malignant ? "MALIN" : "BENIN", vrai = p.malignant ? "MALIN" : "BENIN";
        for (int i = 0; i < NOMS.length; i++)
            feat[i].setText(String.format("%+.2f", p.features[i]));

        if (d.modelRound == 0) {                  // modele vide : la reponse n'a aucune valeur
            result.setText("MODELE NON ENTRAINE");
            result.setBackground(GRIS_FOND);
            result.setForeground(Color.DARK_GRAY);
            truth.setText(String.format("<html><center>Patient %d : le modele n'a encore rien appris, "
                + "sa reponse (%s %.0f %%) est due au hasard<br>Vrai diagnostic : %s</center></html>",
                id, pred, 100 * d.probability, vrai));
            history.add(0, String.format("Patient %3d : modele non entraine (reponse au hasard), vrai %s", id, vrai));
            return;
        }

        boolean ok = d.malignant == p.malignant;
        result.setText(String.format("%s   %.1f %%", pred, 100 * d.probability));
        result.setBackground(d.malignant ? ROUGE_FOND : VERT_FOND);
        result.setForeground(d.malignant ? ROUGE : VERT);
        truth.setText(String.format("<html><center>Patient %d  |  vrai diagnostic : %s -> <b>%s</b><br>"
            + "modele du tour %d  |  appel CORBA : %d ms</center></html>",
            id, vrai, ok ? "CORRECT" : "ERREUR", d.modelRound, ms));
        done++;
        if (ok) correct++;
        score.setText(String.format("Diagnostics de la session : %d, dont %d corrects", done, correct));
        history.add(0, String.format("Patient %3d : %s (%.1f %%), vrai %s -> %s (modele du tour %d)",
                                     id, pred, 100 * d.probability, vrai, ok ? "correct" : "ERREUR", d.modelRound));
    }

    void testAll(final JButton b) {
        b.setEnabled(false);
        new SwingWorker<long[], Integer>() {
            protected long[] doInBackground() throws Exception {
                long ok = 0, mal = 0, found = 0, round = 0, t0 = System.nanoTime();
                for (int i = 0; i < n; i++) {
                    Patient p = agg.getTestPatient(i);
                    Diagnosis d = agg.predict(p.features);
                    round = d.modelRound;
                    if (d.malignant == p.malignant) ok++;
                    if (p.malignant) { mal++; if (d.malignant) found++; }
                    if (i % 10 == 0) publish(i);
                }
                return new long[] {ok, mal, found, (System.nanoTime() - t0) / 1000000, round};
            }
            protected void process(java.util.List<Integer> c) {
                b.setText("Test en cours... " + c.get(c.size() - 1) + "/" + n);
            }
            protected void done() {
                b.setEnabled(true);
                b.setText("Tester les " + n + " patients");
                try {
                    long[] r = get();
                    String msg = String.format(
                        "Modele du tour %d : %d patients testes en %.1f s (%d appels CORBA, %.1f ms par appel)%n%n"
                        + "Precision : %d/%d = %.1f %%%nCancers detectes (sensibilite) : %d/%d = %.1f %%",
                        r[4], n, r[3] / 1000.0, 2 * n, r[3] / (2.0 * n),
                        r[0], n, 100.0 * r[0] / n, r[2], r[1], 100.0 * r[2] / r[1]);
                    if (r[4] == 0) msg += "\n\nAttention : modele non entraine, ces chiffres sont dus au hasard.";
                    JOptionPane.showMessageDialog(PosteMedecin.this, msg, "Evaluation complete",
                                                  JOptionPane.INFORMATION_MESSAGE);
                } catch (ExecutionException ex) {
                    handle(ex.getCause());
                } catch (InterruptedException ex) { }
            }
        }.execute();
    }

    public static void main(String[] args) throws Exception {
        try {
            UIManager.setLookAndFeel(UIManager.getSystemLookAndFeelClassName());   // apparence Windows
        } catch (Exception e) { }
        String vmIp = args.length > 0 ? args[0] : "192.168.56.101";
        ORB orb = ORB.init(new String[0], null);
        NamingContextExt ns = NamingContextExtHelper.narrow(
            orb.string_to_object("corbaloc::" + vmIp + ":2809/NameService"));
        final Aggregator agg = AggregatorHelper.narrow(ns.resolve_str("Aggregator"));
        SwingUtilities.invokeLater(() -> new PosteMedecin(agg).setVisible(true));
    }
}
