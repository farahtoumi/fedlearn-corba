#!/usr/bin/env python3
"""Etape 1 : premier serveur CORBA (Python, VM). Repond a sayHello."""
import sys
from omniORB import CORBA
import CosNaming
import Hello
import Hello__POA


class GreeterImpl(Hello__POA.Greeter):
    def sayHello(self, name):
        print("Appel recu de :", name, flush=True)
        return "Bonjour " + name + ", ici la VM (vm-fedlearn)"


orb = CORBA.ORB_init(sys.argv, CORBA.ORB_ID)
poa = orb.resolve_initial_references("RootPOA")
ref = GreeterImpl()._this()

ns = orb.resolve_initial_references("NameService")._narrow(CosNaming.NamingContext)
name = [CosNaming.NameComponent("Greeter", "")]
try:
    ns.bind(name, ref)
except CosNaming.NamingContext.AlreadyBound:
    ns.rebind(name, ref)

poa._get_the_POAManager().activate()
print("Serveur CORBA pret", flush=True)
orb.run()
