import math
from docplex.mp.model import Model

# =====================================================================
# 1. CARICAMENTO E FILTRAGGIO ISTANZA (VIDAL -> LIANG)
# =====================================================================
def carica_sottoinsieme_vidal(filepath, max_clienti=6):
    """
    Legge il file pr11a.txt ed estrae un sottoinsieme di clienti per il test MILP.
    
    1. Si caricano ESCLUSIVAMENTE i clienti con f_i = 1 (singola visita).
    2. Si legge solo la scadenza massima b_i (ultima colonna), ignorando e_i.
    """
    coordinate, domanda, chiusura_finestra = {}, {}, {}
    clienti_filtrati = []
    
    with open(filepath, 'r') as file:
        lines = file.readlines()
        
        # 1. Estrazione dinamica delle righe contenenti i nodi
        dati_nodi = []
        for line in lines[1:]: # Saltiamo la riga 0 (intestazione principale)
            data = line.strip().split()
            # Ignoriamo le righe vuote
            if not data:
                continue
            # Ignoriamo le righe dei parametri di periodo (che hanno solo 2 valori, es. "450 200")
            if len(data) <= 2: 
                continue
            
            dati_nodi.append(data)
            
        # 2. Il primo elemento valido trovato è sempre il deposito (ID 0)
        depot_data = dati_nodi[0]
        coordinate[0] = (float(depot_data[1]), float(depot_data[2]))
        domanda[0] = 0
        chiusura_finestra[0] = int(depot_data[-1])
        
        # 3. Scansione dei clienti (dal secondo elemento in poi)
        for data in dati_nodi[1:]:
            id_nodo = int(data[0])
            f_i = int(data[5])  # Frequenza di visita
            
            # Filtro: Consideriamo solo clienti con f_i = 1
            if f_i == 1:
                clienti_filtrati.append(id_nodo)
                coordinate[id_nodo] = (float(data[1]), float(data[2]))
                domanda[id_nodo] = int(data[4])
                chiusura_finestra[id_nodo] = int(data[-1])
                
                # Interrompiamo la lettura quando raggiungiamo il numero di clienti per il test
                if len(clienti_filtrati) == max_clienti:
                    break
                    
    return clienti_filtrati, coordinate, domanda, chiusura_finestra

# --- PARAMETRI DI TEST ---
FILEPATH = "c:/tesiWS/pr11a.txt"
N_CLIENTI_TEST = 10   # Sottoinsieme di clienti con f_i=1 per il test esatto
N_VEICOLI = 2        # Veicoli per periodo (K)
N_PERIODI = 2        # Periodi nell'orizzonte (P)

# Caricamento dinamico dei dati filtrati
CUST, coords, q, b = carica_sottoinsieme_vidal(FILEPATH, max_clienti=N_CLIENTI_TEST)
V = [0] + CUST
K = list(range(1, N_VEICOLI + 1))
P = list(range(1, N_PERIODI + 1))

# Parametri operativi di Liang / Vidal
C = 200                                 # Capacità massima veicolo (da Vidal)
tl = 450                                # Durata di un periodo (da Vidal)
vel = 1.0                               # Velocità (vel=1 imposta che dist = tempo)
phi = 0.00036                           # Tasso deterioramento al minuto (da Liang)
c = 1.5                                 # Costo unitario trasporto (da Liang)
c_prime = 50                            # Costo setup veicolo (da Liang)
M = 10000                               # Big-M per disattivare i vincoli

# Impostazione limite epsilon-constraint per la prova
epsilon_fissato = 0.05

# Calcolo matrice distanze e tempi
d = {}
t_travel = {}
for i in V:
    for j in V:
        if i == j:
            d[i, j], t_travel[i, j] = 0.0, 0.0
        else:
            dist = math.hypot(coords[i][0] - coords[j][0], coords[i][1] - coords[j][1])
            d[i, j] = dist
            t_travel[i, j] = dist / vel

domanda_totale = sum(q[i] for i in CUST)

print(f"=== MILP CPLEX: TEST SU {len(CUST)} CLIENTI (Filtro f_i=1) ===")
print(f"Clienti caricati: {CUST}")
print(f"Capacità C={C}, Durata periodo tl={tl}, Epsilon={epsilon_fissato}\n")


# =====================================================================
# 2. COSTRUZIONE DEL MODELLO MATEMATICO (FORMULAZIONE LIANG ET AL.)
# =====================================================================
mdl = Model(name='BO-MP-VRPPG_Exact_Test')

# --- VARIABILI DECISIONALI ---
x = mdl.binary_var_dict([(i, j, k, p) for i in V for j in V for k in K for p in P], name='x')
y = mdl.binary_var_dict([(i, k, p) for i in CUST for k in K for p in P], name='y')
t = mdl.continuous_var_dict([(i, k, p) for i in V for k in K for p in P], lb=0, name='t')
beta = mdl.continuous_var_dict([(i, k, p) for i in CUST for k in K for p in P], lb=0, name='beta')

# --- FUNZIONE OBIETTIVO (Eq. 1 - Costi operativi f1) ---
costo_trasporto = mdl.sum(c * x[i, j, k, p] * d[i, j] for i in V for j in V for k in K for p in P)
costo_setup = mdl.sum(c_prime * x[0, j, k, p] for j in CUST for k in K for p in P)
mdl.minimize(costo_trasporto + costo_setup)

# --- VINCOLI STRUTTURALI ---

# Divieto di loop diretti
for i in V:
    for k in K:
        for p in P:
            mdl.add_constraint(x[i, i, k, p] == 0)

# Eq 3: Conservazione del flusso
for i in V:
    for k in K:
        for p in P:
            mdl.add_constraint(mdl.sum(x[h, i, k, p] for h in V) - mdl.sum(x[i, j, k, p] for j in V) == 0)

# Eq 4: Massimo una partenza dal deposito per veicolo in ogni periodo
for k in K:
    for p in P:
        mdl.add_constraint(mdl.sum(x[0, j, k, p] for j in CUST) <= 1)

# Eq 5: Ogni cliente viene servito esattamente una volta nell'orizzonte temporale
for i in CUST:
    mdl.add_constraint(mdl.sum(y[i, k, p] for k in K for p in P) == 1)

# Eq 6: Relazione tra x e y
for i in CUST:
    for k in K:
        for p in P:
            mdl.add_constraint(y[i, k, p] <= mdl.sum(x[h, i, k, p] for h in V))

# Eq 7: Vincolo di capacità del veicolo
for k in K:
    for p in P:
        mdl.add_constraint(mdl.sum(y[i, k, p] * q[i] for i in CUST) <= C)


# --- ROTTURA SIMMETRIA SUI PERIODI ---
# Il numero totale di clienti serviti nel periodo p deve essere >= a quelli del periodo p+1
for p in range(1, N_PERIODI): 
    mdl.add_constraint(
        mdl.sum(y[i, k, p] for i in CUST for k in K) >= 
        mdl.sum(y[i, k, p+1] for i in CUST for k in K),
        ctname=f"symmetry_breaking_period_{p}"
    )
'''
#prova per vedere se migliorasse il tempo di risoluzione, ma non ha migliorato nulla.
 
# Il numero totale di clienti nel veicolo k deve essere >= a quelli del veicolo k+1
for p in P:
    for k in K[:-1]:  # Escludiamo l'ultimo 
        mdl.add_constraint(
            mdl.sum(y[i, k, p] for i in CUST) >=
            mdl.sum(y[i, k+1, p] for i in CUST),
            ctname=f"symmetry_breaking_level_{k}_{p}"
        )
'''

# --- VINCOLI TEMPORALI (MODELLO LIANG ET AL.) ---

# Eq 8: MTZ per propagazione dei tempi ed eliminazione subtour
for i in V:
    for j in CUST:
        for k in K:
            for p in P:
                mdl.add_constraint(t[i, k, p] + t_travel[i, j] - t[j, k, p] <= M * (1 - x[i, j, k, p]))
                #mdl.add_constraint(t[j, k, p] <= t[i, k, p] + t_travel[i, j] + M * (1 - x[i, j, k, p]))

# Eq 9: Rispetto della finestra temporale limite b_i
for i in CUST:
    for k in K:
        for p in P:
            mdl.add_constraint(t[i, k, p] <= b[i] + M * (1 - y[i, k, p]))

# Eq 11: Inizio cumulativo del periodo p
# NOTA TEMPORALE: Nel modello continuo di Liang, t_0 per il periodo p parte a (p-1)*tl.
# Se t_0 del periodo p sfora la finestra b_i del cliente, CPLEX forzerà y=0 per quel periodo,
# assegnando il cliente a un periodo precedente ammissibile.
for k in K:
    for p in P:
        #mdl.add_constraint(t[0, k, p] == (p - 1) * tl)
        mdl.add_constraint(t[0, k, p] == 0)

# Eq 12: Limite sulla durata/distanza massima della rotta nel periodo
for k in K:
    for p in P:
        mdl.add_constraint(mdl.sum(x[i, j, k, p] * d[i, j] for i in V for j in V) <= tl * vel)

# --- VINCOLI SULLA QUALITA' (Linearizzazione Eq. 15) ---
for i in CUST:
    for k in K:
        for p in P:
            # Tempo fuori dal deposito = t[i,k,p] - t[0,k,p]
            mdl.add_constraint(beta[i, k, p] >= phi * (t[i, k, p] - t[0, k, p]) - M * (1 - y[i, k, p]))
            mdl.add_constraint(beta[i, k, p] <= phi * (t[i, k, p] - t[0, k, p]) + M * (1 - y[i, k, p]))
            mdl.add_constraint(beta[i, k, p] <= M * y[i, k, p])
            mdl.add_constraint(beta[i, k, p] >= 0)

# Vincolo Epsilon-Constraint su f2 (Deterioramento Medio)
deterioramento_medio = mdl.sum(beta[i, k, p] * q[i] for i in CUST for k in K for p in P) / domanda_totale
mdl.add_constraint(deterioramento_medio <= epsilon_fissato)

'''

# =====================================================================
# INIEZIONE WARM START (MIP START) DALL'EURISTICA
# =====================================================================

# Rotte finali ottenute dall'euristica (f1 = 1816.47, f2 = 0.04054)
rotte_finali = {
    (1, 1): [0, 247, 256, 242, 253, 245, 241, 255, 249, 0],
    (2, 1): [0, 251, 259, 252, 0],
    (1, 2): [0, 260, 248, 257, 243, 0],
    (2, 2): [0, 244, 250, 246, 258, 254, 0]
}

# 1. Crea l'oggetto soluzione
warm_start = mdl.new_solution()

# 2. Imposta le variabili binarie in base alle rotte
for (k, p), rotta in rotte_finali.items():
    for idx in range(len(rotta) - 1):
        nodo_corr = rotta[idx]
        nodo_succ = rotta[idx + 1]
        
        # Attiva l'arco
        warm_start.add_var_value(x[nodo_corr, nodo_succ, k, p], 1)
        
        # Assegna il cliente (escludendo il deposito)
        if nodo_corr != 0:
            warm_start.add_var_value(y[nodo_corr, k, p], 1)

# 3. Inserisce il MIP Start nel modello
mdl.add_mip_start(warm_start)
'''
# =====================================================================
# 3. RISOLUZIONE E OUTPUT
# =====================================================================
#mdl.parameters.timelimit = 600
sol = mdl.solve(log_output=True)

if sol:
    print("=== SOLUZIONE OTTIMA TROVATA DALLA FORMULAZIONE ESATTA ===")
    print(f"Costo Totale Trasporto e Setup (f1): {sol.get_objective_value():.2f}")
    
    f2_effettivo = sum(sol.get_value(beta[i, k, p]) * q[i] for i in CUST for k in K for p in P) / domanda_totale
    print(f"Deterioramento Medio Ottenuto (f2): {f2_effettivo:.5f} (Limite epsilon: {epsilon_fissato})\n")
    
    print("Dettaglio Rotte Ottime (Ordinate):")
    for p in P:
        for k in K:
            archi_attivi = []
            for i in V:
                for j in V:
                    if sol.get_value(x[i, j, k, p]) > 0.5:
                        archi_attivi.append((i, j))
            
            if archi_attivi:
                rotta_ordinata = [0]
                nodo_corrente = 0
                while True:
                    prossimo_arco = next((arco for arco in archi_attivi if arco[0] == nodo_corrente), None)
                    if prossimo_arco:
                        nodo_successivo = prossimo_arco[1]
                        rotta_ordinata.append(nodo_successivo)
                        nodo_corrente = nodo_successivo
                        if nodo_corrente == 0:
                            break
                    else:
                        break
                
                percorso_str = " -> ".join(map(str, rotta_ordinata))
                print(f"  Periodo {p} | Veicolo {k}: {percorso_str}")
else:
    print(f"\n[INFEASIBLE] Nessuna soluzione trovata con epsilon={epsilon_fissato}.")