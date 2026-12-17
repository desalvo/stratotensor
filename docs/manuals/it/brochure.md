# StratoTensor
**Intelligenza unificata. Prestazioni native.**
Anteprima di sviluppo · EUPL-1.2

## Un'unica area di lavoro, dall'edge all'HPC
StratoTensor è un progetto di ricerca open source per una piattaforma AI modulare e self-hosted. L'obiettivo è riunire inferenza, conoscenza privata, training e creazione multimodale in un ambiente consapevole dell'hardware: dai dispositivi ARM alle workstation e ai cluster eterogenei.

## Progettato intorno al tuo hardware
Rilevamento CPU, GPU e NPU, budget espliciti di memoria, scheduling consapevole dell'UMA e backend di accelerazione qualificati singolarmente. Fra i target: AMD Strix Halo, NVIDIA, Apple Silicon e Raspberry Pi. Sono disponibili rilevamento hardware e inferenza testuale CPU offline su un modello verificato di piccole dimensioni; un candidato packed AVX2 ha riprodotto gli stessi token di llama.cpp in un singolo test e 14 casi UTF-8 e 3 conversazioni ChatML hanno superato la parità di tokenizzazione. Esecuzione GPU/NPU e vantaggi rispetto ad altri motori non sono ancora dimostrati.

## Controlla l'intero workflow
Studio offre nell'anteprima ricerca modelli, riferimenti locali, configurazioni di training, bozze multimodali, ricerca testuale ed esportazioni documentali di base. Il bridge opzionale di chat CPU locale include streaming e stop sperimentali. La piattaforma prevista include ingestione RAG completa, training fondazionale, artefatti Office/PDF modificabili, sintesi multimediale e orchestrazione di agenti.

## Modulare, privata, distribuita
Plugin opzionali e GUI installabile separatamente. Canali di aggiornamento firmati indipendenti, amministrazione globale del cluster, placement sensibile alla rete e ripristino cifrato sono obiettivi architetturali. Verifica di worker firmati, controllo locale, anteprima MCP ed export cifrato di metadati sono prime implementazioni.

In sviluppo un'anteprima sorgente ibrida HIP AMD gfx1151; la qualifica fisica e le misure prestazionali sono ancora da effettuare.

## Segui lo sviluppo
https://github.com/desalvo/stratotensor
Bozza di brochure pre-RC: le capacità previste non sono funzionalità di produzione. L’edizione di sviluppo illustrata include una schermata reale di Studio offline. Le misure prestazionali di produzione seguiranno la qualifica.
