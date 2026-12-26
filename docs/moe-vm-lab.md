# CPU MoE recovery in four Linux guests

The optional [four-guest harness](../apps/cluster/moe_vm_lab.py) runs the [operator test](moe-lab.md#replay-on-separately-provisioned-linux-machines) on one disposable Ubuntu 24.04 x86-64 runner. Use a trusted checkout, the installed distribution kernel, its matching virtio modules, and at least 4 GiB available memory. The runner must have no production credentials. Run these setup commands only on that disposable machine.

```sh
set -eu
sudo apt-get update -qq
sudo apt-get install -y --no-install-recommends qemu-system-x86 busybox-static cpio zstd kmod python3-venv
modprobe --show-depends virtio_net
modprobe --show-depends virtio_pci
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
/usr/bin/python3 -m venv "$tmp/env"
"$tmp/env/bin/python" -m pip install --only-binary=:all: --no-deps numpy==2.3.5
sudo cat "/boot/vmlinuz-$(uname -r)" > "$tmp/kernel"
python3 -IB tests/test_moe_vm.py
"$tmp/env/bin/python" -IB apps/cluster/moe_vm_lab.py "$tmp/kernel"
```

The two modprobe commands inspect dependencies without loading anything. If a driver is unavailable use a runner with matching Ubuntu modules. The harness requires an unprivileged user. It prefers KVM when already accessible and otherwise selects QEMU software emulation. The four machines each have one vCPU, 768 MiB RAM and an ephemeral initramfs assembled from the installed kernel modules, BusyBox, Python runtime, NumPy wheel, their libraries and the selected repository sources. No external VM image is needed. The guest CPU and OpenBLAS use a common Nehalem profile. A separate process checks an FP32 matrix product before the worker opens a listener. The guest provides 32 MiB for shared memory and at least 32 MiB of stack.

Three Unix socket pairs carry Ethernet frames on separate private /30 subnets. Each worker connects to one coordinator interface. The harness creates no TAP device, host network listener, NAT, port forwarding or host filesystem mount. Guest setup drops privileges before invoking the trainer. A temporary CA issues four distinct identities on the runner. Only the coordinator guest receives the documents. The host relays private worker reports to the coordinator over virtual serial ports. The coordinator independently opens the saved checkpoints and evaluates the documents before printing the aggregate result.

Require four distinct boot observations, five sessions, a worker disconnect at step five, recovery from step four, and all 135 tensors plus both archive digests matching serial training at step 12. The script cleans up its own guests and temporary files on normal or handled exit. An interrupted or timed-out job requires discarding the runner. Host topology, independent certificate provisioning, a physical host outage and cross-host throughput remain unverified. Keep the aggregate with the exact source SHA. Never retain raw serial logs, credentials or guest images.

## Ripristino su quattro macchine virtuali Linux

Il [laboratorio](../apps/cluster/moe_vm_lab.py) esegue la [prova per operatori](moe-lab.md#prova-su-macchine-linux-predisposte-separatamente) su un solo runner Ubuntu 24.04 x86-64 dedicato e temporaneo. Servono sorgenti verificati, kernel della distribuzione, moduli virtio corrispondenti e almeno 4 GiB di memoria disponibile. Non usare credenziali di produzione. Eseguire i comandi riportati sopra solo su questa macchina temporanea. Le due chiamate a modprobe elencano le dipendenze senza caricare moduli.

Lo script gira come utente normale e usa KVM se disponibile, altrimenti l’emulazione software QEMU. Ogni macchina virtuale riceve una vCPU, 768 MiB e un initramfs costruito localmente con i moduli del kernel, BusyBox, Python, NumPy, librerie e sorgenti selezionati. La CPU virtuale e OpenBLAS usano lo stesso profilo Nehalem. Un processo separato controlla un prodotto di matrici FP32 prima di accettare connessioni. Ogni macchina offre 32 MiB di memoria condivisa e almeno 32 MiB di stack. Tre coppie di socket Unix trasportano i frame Ethernet su altrettante sottoreti private /30 tra il coordinatore e i singoli worker. Non vengono creati bridge, porte di rete sull’host, NAT o montaggi del filesystem ospitante. Ogni macchina abbandona i privilegi prima di avviare il training.

Una CA temporanea del runner rilascia quattro identità. Solo il coordinatore riceve i documenti. Le ricevute viaggiano sulle porte seriali virtuali. Il coordinatore riapre i checkpoint e ripete la valutazione prima di produrre il riepilogo. La verifica richiede quattro avvii distinti, cinque sessioni, disconnessione al quinto passo e ripresa dal quarto. Al passo dodici devono coincidere tutti i 135 tensori e le impronte dei due archivi. Conservare solo il riepilogo con lo SHA dei sorgenti. Scartare il runner al termine, anche se la prova viene interrotta. Restano da verificare su macchine fisiche separate il guasto di un host, la gestione indipendente delle credenziali e le prestazioni fra nodi.
