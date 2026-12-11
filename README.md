# Vehicle Routing Problem per merci deperibili: modelli e algoritmi

Codice della mia tesi di laurea triennale in Ingegneria Informatica (Università della Calabria, a.a. 2025/2026, relatrice Prof.ssa Giovanna Miglionico).

*Bachelor's thesis code: a three-phase heuristic and an exact MILP model (IBM CPLEX) for a multi-period Vehicle Routing Problem with perishable goods.*

Il progetto affronta la pianificazione delle consegne di merci deperibili su più giorni: bisogna ridurre i costi di trasporto e, allo stesso tempo, consegnare la merce abbastanza fresca. Il repository contiene:

- un **modello matematico esatto** (MILP), risolto con IBM CPLEX;
- un'**euristica in tre fasi** che trova soluzioni di buona qualità in pochi millisecondi, anche dove il solutore esatto non arriva.

![Rotte trovate dall'euristica sull'istanza da 20 clienti](img/rotte_test4_euristica.png)

*Rotte trovate dall'euristica sull'istanza da 20 clienti (2 veicoli, 2 giornate): in pochi millisecondi, dove CPLEX esaurisce la memoria.*
