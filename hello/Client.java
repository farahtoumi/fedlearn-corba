import org.omg.CORBA.ORB;
import org.omg.CosNaming.*;
import Hello.*;

public class Client {
    public static void main(String[] args) throws Exception {
        String vmIp = args.length > 0 ? args[0] : "192.168.56.101";
        ORB orb = ORB.init(args, null);

        org.omg.CORBA.Object nsRef =
            orb.string_to_object("corbaloc::" + vmIp + ":2809/NameService");
        NamingContextExt ns = NamingContextExtHelper.narrow(nsRef);

        Greeter g = GreeterHelper.narrow(ns.resolve_str("Greeter"));
        System.out.println(g.sayHello("Client Windows"));
    }
}
