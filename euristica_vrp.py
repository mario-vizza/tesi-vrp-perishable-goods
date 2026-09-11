import math
import copy
import time

# =====================================================================
# 1. CARICAMENTO DATI ISTANZA (ADATTAMENTO VIDAL -> LIANG)
# =====================================================================
def carica_istanza(filepath):
    """
    Legge il file di Vidal.
    1. Si caricano ESCLUSIVAMENTE i clienti che richiedono una singola visita (f_i = 1). 
       I clienti con f_i > 1 vengono scartati a monte per evitare l'introduzione 
       di variabili di assegnazione temporale complesse (z_ir) non previste in questa fase.
    2. Si estrae unicamente la scadenza temporale massima b_i (ultima colonna), 
       ignorando eventuali finestre di apertura anticipate (e_i) per rispettare 
       l'assunzione di scadenza singola del modello di Liang.
    """
    coordinate, domanda, chiusura_finestra = {}, {}, {}
    
    with open(filepath, 'r') as file:
        lines = file.readlines()
        
        header = lines[0].strip().split()
        n_veicoli = int(header[1])
        n_periodi = int(header[3])
        
        for line in lines[5:]:
            data = line.strip().split()
            if not data:
                continue
                
            id_nodo = int(data[0])
            
            # Se è un cliente (ID > 0), controlliamo la frequenza (colonna 'f', indice 5)
            if id_nodo != 0:
                f_i = int(data[5])
                if f_i > 1:
                    continue  # SCARTIAMO fisicamente il cliente dall'istanza
                    
            coordinate[id_nodo] = (float(data[1]), float(data[2]))
            domanda[id_nodo] = int(data[4])
            # Il modello di Liang prevede solo la scadenza b_i (ultima colonna)
            chiusura_finestra[id_nodo] = int(data[-1])
            
    return n_veicoli, n_periodi, coordinate, domanda, chiusura_finestra


def carica_istanza_ridotta(filepath, max_clienti=10):
    """
    Versione ridotta per test rapidi sul sottoinsieme di clienti con f_i = 1.
    """
    coordinate, domanda, chiusura_finestra = {}, {}, {}
    clienti_letti = 0
    
    with open(filepath, 'r') as file:
        lines = file.readlines()
        
        header = lines[0].strip().split()
        n_veicoli = 2
        n_periodi = 2
        
        for line in lines[5:]:
            data = line.strip().split()
            if not data:
                continue
                
            id_nodo = int(data[0])
            
            # Controllo per i nodi cliente
            if id_nodo != 0:
                f_i = int(data[5])
                if f_i > 1:
                    continue  # Scarta visite multiple
                
                clienti_letti += 1
                    
            coordinate[id_nodo] = (float(data[1]), float(data[2]))
            domanda[id_nodo] = int(data[4])
            chiusura_finestra[id_nodo] = int(data[-1])
            
            # Interrompe la lettura quando abbiamo i N clienti validi + il deposito
            if clienti_letti == max_clienti:
                break
                
    return n_veicoli, n_periodi, coordinate, domanda, chiusura_finestra


filepath = "c:/tesiWS/pr11a.txt" 
n_vehicles, n_periods, coords, q, b = carica_istanza_ridotta(filepath, max_clienti=20)
#n_vehicles, n_periods, coords, q, b = carica_istanza(filepath)


# Gli ID non sono più sequenziali da 1 a N. Creiamo gli insiemi leggendo le chiavi caricate.
V = list(coords.keys())       
CUST = [nodo for nodo in V if nodo != 0]

# =====================================================================
# PARAMETRI OPERATIVI (MODELLO LIANG ET AL.)
# =====================================================================
C = 200                 # Capacità massima del veicolo
vel = 1.0               # Velocità di percorrenza unitaria (imposta che Distanza == Tempo)
tl = 450                # Durata massima del turno/periodo lavorativo
phi = 0.00036           # Tasso di deterioramento della merce al minuto
max_epsilon = 0.05      # Soglia massima ammissibile per il deterioramento medio (f2)     

# =====================================================================
# 2. CALCOLO DISTANZE E TEMPI DI VIAGGIO
# =====================================================================
d = {}         
t_travel = {}  

for i in V:
    for j in V:
        if i == j:
            d[i, j], t_travel[i, j] = 0.0, 0.0
        else:
            distanza = math.hypot(coords[i][0] - coords[j][0], coords[i][1] - coords[j][1])
            d[i, j] = distanza
            # MODIFICA PROF: Poiché vel = 1, distanza e tempo coincidono
            t_travel[i, j] = distanza / vel


# =====================================================================
# 3. FASE 1: EURISTICA COSTRUTTIVA 
# =====================================================================
def costruttiva_nearest_neighbor(CUST, n_vehicles, n_periods, C, tl, q, b, d, t_travel, phi, max_epsilon, domanda_totale):
    """
    Costruisce la soluzione iniziale valutando iterativamente i clienti non visitati 
    rispettando i controlli di ammissibilità strutturali (Capacità, Finestre Temporali, Turno e Deterioramento).
    """

    clienti_non_visitati = set(CUST)
    rotte = {}
    deterioramento_totale_globale = 0.0
    
    for periodo in range(1, n_periods + 1):
        for veicolo in range(1, n_vehicles + 1):
            nodo_corrente = 0
            carico_corrente = 0
            tempo_corrente = 0.0
            deterioramento_rotta_corrente = 0.0
            rotta_veicolo = [0]
            
            while clienti_non_visitati:
                miglior_cliente = None
                costo_minimo = float('inf')
                miglior_tempo_servizio = 0
                miglior_det_aggiuntivo = 0.0
                
                for cliente_candidato in clienti_non_visitati:
                    # 1. AMMISSIBILITÀ: Controllo Capacità (q_i)
                    if carico_corrente + q[cliente_candidato] > C:
                        continue
                    
                    tempo_arrivo = tempo_corrente + t_travel[nodo_corrente, cliente_candidato]
                    tempo_inizio_servizio = tempo_arrivo
                    
                    # 2. AMMISSIBILITÀ: Controllo Finestra Temporale (b_i)
                    if tempo_inizio_servizio > b[cliente_candidato]:
                        continue

                    # 3. AMMISSIBILITÀ: Controllo Rientro al Deposito entro la durata del turno (tl)
                    tempo_ritorno_deposito = tempo_inizio_servizio + t_travel[cliente_candidato, 0]
                    if tempo_ritorno_deposito > b[0] or tempo_ritorno_deposito > tl:
                        continue
                        
                    # 4. AMMISSIBILITÀ: Controllo Deterioramento (Media di rotta vincolata da epsilon)
                    det_aggiuntivo = (phi * tempo_inizio_servizio) * q[cliente_candidato]
                    carico_stimato = carico_corrente + q[cliente_candidato]
                    f2_rotta_stimato = (deterioramento_rotta_corrente + det_aggiuntivo) / carico_stimato
                    
                    if f2_rotta_stimato > max_epsilon:
                        continue 
                        
                    # "SCEGLI IL PIÙ VICINO E AGGIUNGILO ALLA ROTTA"
                    costo_inserimento = d[nodo_corrente, cliente_candidato]
                    
                    if costo_inserimento < costo_minimo:
                        costo_minimo = costo_inserimento
                        miglior_cliente = cliente_candidato
                        miglior_tempo_servizio = tempo_inizio_servizio
                        miglior_det_aggiuntivo = det_aggiuntivo
                
                if miglior_cliente is None:
                    break
                    
                nodo_corrente = miglior_cliente
                carico_corrente += q[miglior_cliente]
                tempo_corrente = miglior_tempo_servizio
                deterioramento_rotta_corrente += miglior_det_aggiuntivo
                
                clienti_non_visitati.remove(miglior_cliente)
                rotta_veicolo.append(miglior_cliente)
            
            rotta_veicolo.append(0)
            if len(rotta_veicolo) > 2:
                rotte[(veicolo, periodo)] = rotta_veicolo
                deterioramento_totale_globale += deterioramento_rotta_corrente
            
    return rotte, clienti_non_visitati, deterioramento_totale_globale

# =====================================================================
# 3.1. FASE 2: VALIDATORE E 2-OPT
# =====================================================================
def valuta_rotta_singola(rotta, p, tl, q, b, d, t_travel, phi):
    """
    Funzione di supporto per validare la fattibilità e calcolare costi e deterioramento 
    di una singola rotta in base alle specifiche temporali e di capacità.
    """
    carico_corrente = 0
    deterioramento_rotta = 0.0
    costo_distanza = 0.0
    
    tempo_corrente = 0.0
    
    for idx in range(1, len(rotta)):
        nodo_prec = rotta[idx - 1]
        nodo_curr = rotta[idx]
        
        costo_distanza += d[nodo_prec, nodo_curr]
        
        if nodo_curr != 0:
            carico_corrente += q[nodo_curr]
            if carico_corrente > C: 
                return False, float('inf'), float('inf') 
        
        tempo_arrivo = tempo_corrente + t_travel[nodo_prec, nodo_curr]
        
        if nodo_curr == 0:
            if tempo_arrivo > b[0]:
                return False, float('inf'), float('inf') 
            
            if tempo_arrivo > tl:
                return False, float('inf'), float('inf')
                
            break
            
        tempo_inizio_servizio = tempo_arrivo
        
        # Controllo unica finestra temporale b_i
        if tempo_inizio_servizio > b[nodo_curr]:
            return False, float('inf'), float('inf') 
            
        tempo_corrente = tempo_inizio_servizio
        
        tempo_fuori_deposito = tempo_corrente
        deterioramento_rotta += (phi * tempo_fuori_deposito) * q[nodo_curr]
        
    return True, costo_distanza, deterioramento_rotta

def applica_2opt_rotta(rotta_iniziale, p, tl, q, b, d, t_travel, phi, max_epsilon, domanda_totale):
    """
    Operatore 2-Opt: Rimozione di due archi non adiacenti 
    per eliminare gli incroci geometrici e ridurre la distanza totale, 
    verificando la fattibilità temporale e il rispetto del limite epsilon parziale.
    """

    rotta_ottimizzata = rotta_iniziale.copy()
    miglioramento = True
    
    _, miglior_costo, miglior_det = valuta_rotta_singola(rotta_ottimizzata, p, tl, q, b, d, t_travel, phi)
    
    iterazione = 0
    while miglioramento:
        miglioramento = False
        n_nodi = len(rotta_ottimizzata)
        
        for idx_taglio_i in range(1, n_nodi - 2):
            for idx_taglio_j in range(idx_taglio_i + 1, n_nodi - 1):

                # Inversione della sequenza compresa tra i due tagli (scambio archi non adiacenti)
                nuova_rotta = (
                    rotta_ottimizzata[:idx_taglio_i] + 
                    rotta_ottimizzata[idx_taglio_i : idx_taglio_j + 1][::-1] + 
                    rotta_ottimizzata[idx_taglio_j + 1:]
                )
                
                is_feasible, nuovo_costo, nuovo_det = valuta_rotta_singola(nuova_rotta, p, tl, q, b, d, t_travel, phi)
                
                if is_feasible:
                    f2_parziale = nuovo_det / domanda_totale
                    if nuovo_costo < miglior_costo - 1e-4 and f2_parziale <= max_epsilon:
                        iterazione += 1
                        rotta_ottimizzata = nuova_rotta
                        miglior_costo = nuovo_costo
                        miglior_det = nuovo_det
                        miglioramento = True
                        break
            if miglioramento:
                break
                
    return rotta_ottimizzata, miglior_costo, miglior_det


# =====================================================================
# 3.2. FASE 3: RELOCATE INTER-PERIODO 
# =====================================================================
def applica_relocate_inter_periodo(rotte_iniziali, n_periods, n_vehicles, tl, q, b, d, t_travel, phi, max_epsilon, domanda_totale):
    """
    Operatore Relocate Inter-Periodo: Spostamento di un cliente 
    da una rotta/periodo a un'altra per ridurre il deterioramento della rotta più lunga,
    vincolato rigorosamente al non incremento dei costi economici globali (f1 <= 0).
    """

    import copy
    rotte_opt = copy.deepcopy(rotte_iniziali)
    miglioramento = True
    
    c = 1.5      # Costo unitario di trasporto
    c_prime = 50 # Costo fisso di setup veicolo
    
    while miglioramento:
        miglioramento = False
        
        for p in range(1, n_periods + 1):
            for k in range(1, n_vehicles + 1):
                if (k, p) not in rotte_opt:
                    rotte_opt[(k, p)] = [0, 0]
                    
        chiavi_attive = [(k, p) for (k, p), r in rotte_opt.items() if len(r) > 2]
        
        for veicolo_orig, periodo_orig in chiavi_attive:
            rotta_origine = rotte_opt[(veicolo_orig, periodo_orig)]
            
            for idx_cliente in range(1, len(rotta_origine) - 1):
                cliente_da_spostare = rotta_origine[idx_cliente]
                
                for periodo_dest in range(1, n_periods + 1):
                    for veicolo_dest in range(1, n_vehicles + 1):
                        if (veicolo_orig, periodo_orig) == (veicolo_dest, periodo_dest):
                            continue
                            
                        rotta_destinazione = rotte_opt[(veicolo_dest, periodo_dest)]
                        
                        for idx_inserimento in range(1, len(rotta_destinazione)):
                            nuova_origine = rotta_origine[:idx_cliente] + rotta_origine[idx_cliente + 1:]
                            nuova_destinazione = (
                                rotta_destinazione[:idx_inserimento] + 
                                [cliente_da_spostare] + 
                                rotta_destinazione[idx_inserimento:]
                            )
                            
                            ok_orig, cost_nuova_orig, det_nuova_orig = valuta_rotta_singola(nuova_origine, periodo_orig, tl, q, b, d, t_travel, phi)
                            ok_dest, cost_nuova_dest, det_nuova_dest = valuta_rotta_singola(nuova_destinazione, periodo_dest, tl, q, b, d, t_travel, phi)
                            
                            if ok_orig and ok_dest:
                                _, cost_vecchia_orig, det_vecchia_orig = valuta_rotta_singola(rotta_origine, periodo_orig, tl, q, b, d, t_travel, phi)
                                _, cost_vecchia_dest, det_vecchia_dest = valuta_rotta_singola(rotta_destinazione, periodo_dest, tl, q, b, d, t_travel, phi)
                                
                                # Variazione del deterioramento
                                delta_det = (det_nuova_orig + det_nuova_dest) - (det_vecchia_orig + det_vecchia_dest)
                                
                                # Variazione del costo f1 (Distanze + eventuali costi fissi di setup veicolo)
                                delta_costo = c * ((cost_nuova_orig + cost_nuova_dest) - (cost_vecchia_orig + cost_vecchia_dest))
                                if len(nuova_origine) <= 2:
                                    delta_costo -= c_prime  # Risparmio di un veicolo
                                if len(rotta_destinazione) <= 2 and len(nuova_destinazione) > 2:
                                    delta_costo += c_prime  # Apertura di un nuovo veicolo
                                    
                                # CALCOLO DETERIORAMENTO GLOBALE STIMATO PER VERIFICARE EPSILON
                                det_totale_corrente = sum(valuta_rotta_singola(r, p_att, tl, q, b, d, t_travel, phi)[2] for (k_att, p_att), r in rotte_opt.items() if len(r) > 2)
                                f2_stimato = (det_totale_corrente + delta_det) / domanda_totale
                                
                                # CRITERIO AGGIORNATO: 
                                # 1. Il deterioramento deve comunque rispettare il limite epsilon
                                # 2. La mossa deve ridurre il deterioramento DELLA ROTTA PIU' LUNGA 
                                # 3. IL COSTO f1 NON DEVE AUMENTARE (delta_costo <= 0)
                                #if delta_det < -0.5 and delta_costo <= 0.0 and f2_stimato <= max_epsilon:
                                #MIGLIORIAMO IL COSTO ANCHE SE IL DETERIORAMENTO POTREBBE AUMENTARE, MA NON SUPERARE L'EPSILON MASSIMO
                                if delta_costo <= 0.0 and f2_stimato <= max_epsilon:
                                    rotte_opt[(veicolo_orig, periodo_orig)] = nuova_origine
                                    rotte_opt[(veicolo_dest, periodo_dest)] = nuova_destinazione
                                    rotta_origine = nuova_origine 
                                    miglioramento = True
                                    break
                        if miglioramento:
                            break
                    if miglioramento:
                        break
                if miglioramento:
                    break
                    
    rotte_finali = {chiave: rotta for chiave, rotta in rotte_opt.items() if len(rotta) > 2}
    return rotte_finali
# =====================================================================
# 4. ESECUZIONE DEL PIPELINE ALGORITMICO E DIAGNOSTICA
# =====================================================================
if __name__ == "__main__":
    start_time = time.time() 
    domanda_totale = sum(q[i] for i in CUST)

    # --- FASE 1: COSTRUZIONE SOLUZIONE BASELINE ---
    rotte_iniziali, clienti_rimasti, det_tot_iniziale = costruttiva_nearest_neighbor(
        CUST, n_vehicles, n_periods, C, tl, q, b, d, t_travel, phi, max_epsilon, domanda_totale
    )
    
    costo_unitario_distanza = 1.5      
    costo_setup_veicolo = 50           
    
    costo_trasporto_iniziale = 0.0
    for (k, p), rotta in rotte_iniziali.items():
        for idx in range(len(rotta) - 1):
            costo_trasporto_iniziale += costo_unitario_distanza * d[rotta[idx], rotta[idx + 1]]
    
    f1_iniziale = costo_trasporto_iniziale + (costo_setup_veicolo * len(rotte_iniziali))
    f2_iniziale = det_tot_iniziale / domanda_totale
    
    print("=== RISULTATI FASE COSTRUTTIVA (BASELINE S0) ===")
    for (k, p), rotta in rotte_iniziali.items():
        print(f"Periodo {p} | Veicolo {k}: Rotta {rotta}")
    print(f"Costo Totale (f1): {f1_iniziale:.2f}")
    print(f"Deterioramento Medio (f2): {f2_iniziale:.5f}")

    # --- FASE 2: OTTIMIZZAZIONE INTRA-ROTTA (2-OPT) ---
    print(f"\n=== AVVIO FASE 2: 2-OPT (max_epsilon = {max_epsilon}) ===")
    rotte_ottimizzate_2opt = {}
    
    for (k, p), rotta in rotte_iniziali.items():
        if len(rotta) > 2:
            rotta_opt, costo_rotta, det_rotta = applica_2opt_rotta(
                rotta, p, tl, q, b, d, t_travel, phi, max_epsilon, domanda_totale
            )
            rotte_ottimizzate_2opt[(k, p)] = rotta_opt
        else:
            rotte_ottimizzate_2opt[(k, p)] = rotta

    # --- LOG COMPLETO POST 2-OPT ---
    costo_trasporto_2opt = 0.0
    det_totale_2opt = 0.0
    
    for (k, p), rotta in rotte_ottimizzate_2opt.items():
        _, c_rotta, d_rotta = valuta_rotta_singola(rotta, p, tl, q, b, d, t_travel, phi)
        costo_trasporto_2opt += c_rotta
        det_totale_2opt += d_rotta
        
    f1_2opt = (costo_unitario_distanza * costo_trasporto_2opt) + (costo_setup_veicolo * len(rotte_ottimizzate_2opt))
    f2_2opt = det_totale_2opt / domanda_totale
    
    print("\n=== RISULTATI DOPO FASE 2: 2-OPT ===")
    for (k, p), rotta in rotte_ottimizzate_2opt.items():
        print(f"Periodo {p} | Veicolo {k}: Rotta {rotta}")
    print(f"Costo Totale (f1): {f1_2opt:.2f}")
    print(f"Deterioramento Medio (f2): {f2_2opt:.5f}")
    print("==========================================")

    # --- FASE 3: RICERCA LOCALE INTER-PERIODO (RELOCATE) ---
    rotte_finali = applica_relocate_inter_periodo(
        rotte_ottimizzate_2opt, n_periods, n_vehicles, tl, q, b, d, t_travel, phi, max_epsilon, domanda_totale
    )
    
    # --- CALCOLO COSTI E PRESTAZIONI SOLUZIONE FINALE ---
    costo_trasporto_opt = 0.0
    det_totale_opt = 0.0
    
    for (k, p), rotta in rotte_finali.items():
        _, c_rotta, d_rotta = valuta_rotta_singola(rotta, p, tl, q, b, d, t_travel, phi)
        costo_trasporto_opt += c_rotta
        det_totale_opt += d_rotta
            
    f1_opt = (costo_unitario_distanza * costo_trasporto_opt) + (costo_setup_veicolo * len(rotte_finali))
    f2_opt = det_totale_opt / domanda_totale
    
    print("\n=== RISULTATI DOPO RICERCA LOCALE INTER-PERIODO ===")
    for (k, p), rotta in rotte_finali.items():
        print(f"Periodo {p} | Veicolo {k}: Rotta {rotta}")
        
    print(f"Costo Totale (f1): {f1_opt:.2f}")
    print(f"Deterioramento Medio (f2): {f2_opt:.5f}")

    # --- FASE 4: DIAGNOSTICA AVANZATA E ANALISI SATURAZIONE ---
    print("\n=== DEBUG: ANALISI CLIENTI NON VISITATI E SATURAZIONE ===")
    print(f"Clienti totali rimasti a terra: {len(clienti_rimasti)} su {len(CUST)}")

    if clienti_rimasti:
        rimasti_list = list(clienti_rimasti)
        print(f"ID scartati (primi 20): {rimasti_list[:20]}")
        
        domanda_persa = sum(q[i] for i in clienti_rimasti)
        print(f"Domanda totale non soddisfatta: {domanda_persa}")
        
        cap_utilizzata = 0.0
        tempo_utilizzato = 0.0
        rotte_valide = 0
        
        for (k, p), rotta in rotte_iniziali.items():
            if len(rotta) > 2:
                rotte_valide += 1
                carico = sum(q[nodo] for nodo in rotta if nodo != 0)
                cap_utilizzata += (carico / C) * 100.0
                
                tempo_corr = 0.0
                for idx in range(1, len(rotta)):
                    n_prec = rotta[idx - 1]
                    n_curr = rotta[idx]
                    tempo_corr += t_travel[n_prec, n_curr]
                        
                tempo_utilizzato += (tempo_corr / tl) * 100.0

        if rotte_valide > 0:
            avg_cap = cap_utilizzata / rotte_valide
            avg_time = tempo_utilizzato / rotte_valide
            print(f"Saturazione media Capacità Veicoli (C={C}): {avg_cap:.2f}%")
            print(f"Saturazione media Tempo Turno (tl={tl}): {avg_time:.2f}%")
            
            print("\n-> DIAGNOSI AUTOMATICA DEI COLLI DI BOTTIGLIA:")
            if avg_cap > 90:
                print("Il collo di bottiglia principale è la CAPACITÀ. I mezzi rientrano al deposito perché sono pieni, non perché è finito il turno.")
            elif avg_time > 85:
                print("Il collo di bottiglia principale è il TEMPO. I mezzi finiscono il turno (tl) e devono rientrare prima di potersi riempire del tutto.")
            else:
                print("I mezzi rientrano mezzi vuoti e in anticipo. C'è troppa frammentazione: il Nearest Neighbor non trova clienti vicini con finestre temporali compatibili e preferisce tornare al deposito.")
    
    risparmio_f1 = f1_iniziale - f1_opt
    var_f2 = f2_iniziale - f2_opt
    print("\n=== TRADE-OFF OTTENUTO CON L'OTTIMIZZAZIONE ===")
    print(f"Variazione Costo (f1): {-risparmio_f1:+.2f}")
    print(f"Variazione Freschezza (f2): {var_f2:+.5f}")
    end_time = time.time()
    print(f"Tempo di calcolo totale: {end_time - start_time:.4f} secondi")