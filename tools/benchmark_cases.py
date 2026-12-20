# SPDX-License-Identifier: EUPL-1.2
"""Versioned, public Studio tasks. No user prompts, files or external tools."""
import re
import tempfile
import time

from reference_service import BadRequest

CASES = {
    "count": ("Count from one to fifty in English.",32),
    "analysis": ("""You are preparing an engineering decision for a small research observatory. A remote
station records 36 GB of compressed data per day. During a five-day field campaign the uplink is
available for four hours each night, at a sustained 12 megabits per second. Transfers resume after
interruptions. The local disk has 110 GB free when the campaign starts. One previous night was lost
to a storm. A courier can collect a portable disk at noon on day four, at a fixed cost, if booked
today. The scientific team needs quick-look data by the following morning and calibrated data after
the campaign. Quick-look products make up 10 percent of each day's volume. The instrument cannot
be paused while transfers run. Assume decimal units and state when you assume files become available.

Write a decision memo of about 180 words. Work out nightly capacity, the backlog with one missed
night, and whether the disk can overflow before the final transfer. Explain the effect of scheduling
the quick-look products first. Recommend a plan and one monitoring threshold. Give the reasoning
in connected prose and make clear which conclusion changes if the storm occurs on the last night.""",192),
    "code": ("""Review this Python function used to merge temperature samples across two instruments.
Each sample contains sensor, time, sequence and value. Time is an integer UTC second. A packet
may be retransmitted out of order. Two sensors may report in the same second. For each sensor
and time keep the greatest sequence number, keeping the first arrival on ties. The result must
be ordered by time then sensor and the input is a one-shot iterator.

def merge(samples):
    latest = {}
    for packet in samples:
        latest[packet['time']] = packet
    return list(latest.values())

Show a concrete failing input, give corrected runnable Python and explain the time and space
complexity. Include tests for a tie, an empty iterator, and a retransmission from a second sensor.
Do not assume timestamps are unique or sort all packets before deduplication.""",192),
    "italian": ("""Un museo civico prepara una mostra fotografica in tre sale. Il contratto consente
di esporre tutte le immagini, ma solo dodici possono essere riprodotte sul sito. La prima sala
racconta la ricostruzione della città, la seconda il cambiamento del lavoro e la terza raccoglie
testimonianze audio. Le scuole arrivano al mattino. Il giovedì pomeriggio il quartiere organizza
una visita con interprete nella lingua dei segni. L'ascensore della seconda sala è in manutenzione
per una settimana. Esiste un percorso alternativo al piano terra con una postazione multimediale.
La direttrice vuole comunicare le limitazioni in modo preciso e accogliente senza promettere servizi
non disponibili. I diritti dei file audio per la diffusione online sono ancora in negoziazione.

Scrivi in italiano un annuncio per le famiglie e una breve nota interna per i docenti. Distingui
i due registri, suggerisci una modalità di visita accessibile e indica quali autorizzazioni mancano.
Usa circa 170 parole in totale, senza ripetere l'introduzione nelle due parti.""",192),
    "long": ("""You are reviewing a proposed cutover at an imaginary environmental data centre. The
following notes are out of chronological order. Signed change records supersede earlier drafts. Times
are UTC. A maintenance window ends at 10:30. Raw measurements are immutable and may never be dropped.
Only the scheduling service may pause uploads. It pauses them for up to twenty minutes on request.
Clients repeat a timed-out upload after thirty seconds, retaining the original observation identifier.

09:18 Operations. The oldest message in the queue is four minutes old. Replica C, located across
town, reports a completed snapshot at 08:55 and a replication watermark of 09:11. The report displays
the local civil time in its header but the watermark itself is UTC. The dashboard still counts deleted
test records until the next daily refresh. It cannot certify the number of unique measurements.
The primary accepts new files while its checksum scanner runs, so simply comparing directory sizes
while scanning will not prove consistency.

07:40 Draft. Switch all clients directly to C at 09:30 and remove the old host immediately. This
draft assumes a working reverse replication channel and a spare uplink. It was never signed.
A hardware engineer reserved the spare interface for a calibration experiment that cannot be interrupted.

08:45 Network. Traffic from the western valley enters through a narrow radio link that can briefly
fail during rain. No such weather is expected today. A second link is available to the campus only.
An internal transfer rehearsal sustained 80 megabytes per second on the shared uplink, with a forced
upper limit of 50 megabytes per second for migration data while public traffic continues. Use decimal
units. The byte counts below refer to compressed bytes as transferred. Checksum validation can run in
parallel with transfer but final catalogue reconciliation must finish after all bytes arrive.

09:05 Signed revision R7. Target B is approved only if two operators verify a complete manifest,
the queue is empty, the service passes a write/read probe with an isolated namespace, and the final
delta fits the allowable pause. The prior installation must remain available, read only after the
switch, for two days. The incident commander may cancel before allowing production writes. After new
writes are accepted at B, any return to the primary requires an export of those writes, an identifier
reconciliation and a second approval. The reverse replication channel is still unavailable.

09:24 Data integrity. A comparison of B and the primary found 44 gigabytes of payload awaiting
transfer. There are also 200 duplicate identifier entries left by the rehearsal, all in the training
namespace. An operator proposes deleting them together with the raw observations. The retention rule
permits clearing only the training catalogue and requires recording the change. Manifest fields are
observation identifier, byte count and checksum. A duplicate with unequal checksum must be quarantined
and escalated. The manifest generator on B was fixed at 09:20. Discard its earlier counts.

09:26 Staffing. Two operators can start at 09:40. The second leaves at 10:05. A separate observer
can run the probe but cannot sign off on the manifest. The scheduling team estimates exactly four
minutes after the final byte for serial checks, including the probe, queue validation, and sign-off.
A rollback before enabling writes takes ninety seconds. The public website may be stale for fifteen
minutes. That allowance does not apply to the ingest queue or the maximum pause duration.

08:15 Communications. The press office expects a brief explanation for researchers. An old bulletin
promised that the move was complete. That announcement was based on a test environment and has been
withdrawn. The next bulletin must distinguish expected availability from verified restoration.
Avoid attributing any delay to weather without evidence. Calls from field scientists go to the
service desk. The service desk records the observation identifier and the endpoint, not the contents.

09:35 Final dispatch. Exactly 48 gigabytes remain for B. Treat this number as the final delta at the
start of the pause. The migration cap is still in effect. There will be no concurrent background copy.
The commander requires a reserve of at least ninety seconds for rollback inside the twenty-minute
pause, even if every check succeeds. A later maintenance window can be booked without losing data.

Write a decision for the incident commander in about 180 words. Start with the go or no-go decision.
Calculate transfer duration, serial checks and rollback margin. Explain which figures and authority
take precedence. Identify the safest response to the duplicate proposal, the conditions for reversing
a switch after writes, and a concise public update. Ground your reasoning in the notes.""",192),
    "moe": ("""An international team maintains an ocean sensor network. A buoy transmits every twelve
minutes. In the first six hours three consecutive reports are missing, then a late duplicate appears.
Salinity is stable but oxygen drops sharply when the tide reverses. A tourist guide claims this proves
pollution. Sensor calibration is due next week and the wind changed overnight.

Produce a short multilingual briefing in three distinct parts. In English, calculate the expected
number of unique packets and the observed coverage over a half-open six-hour interval. Give a compact
SQL query for counting distinct timestamps per buoy in that interval, avoiding duplicates. In Italian,
explain to local residents why causation is uncertain and propose two independent checks. Keep your
answer factual and concrete, about 180 words. Mention one observation that would distinguish drift
from a genuine environmental change.""",192),
}
QUERY="Meridian Juniper relay handover signed identifier north"
DOCS={
    "north":"Meridian Juniper relay handover. The signed release identifier is JX7429. The north team must switch to the backup link at 16:40 UTC. Preserve the old logs until two independent checks pass.",
    "south":"Meridian Juniper relay inspection on the south route. Test identifier LS9216 applies only to the training console. The south test at 13:15 UTC is unrelated to production.",
    "old":"Meridian relay archive. Last year's north handover used the retired identifier MT1583. The archival export completed at 09:20 UTC.",
    "garden":"Juniper garden project. A volunteer team planted seedlings beside the east station.",
    "coast":"An unrelated weekly coastal tide report covers wind direction and salinity.",
    "radio":"The west radio relay will be tested during the next maintenance window."
}
QUESTION="""Using only the supplied excerpts, start with the signed release identifier and UTC
switch time for the production north link. Cite the source as [north]. Write a handover note of
about 150 words describing which records to preserve, the condition for releasing them, and why
the training and archived records must not be used. Do not repeat any obsolete identifiers or invent missing instructions."""


def retrieve(workload, query):
    from knowledge_index import KnowledgeIndex
    if workload not in ("rag","mcp") or query!=QUERY:
        raise BadRequest("benchmark-workload")
    start=time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="studio-benchmark-") as directory, KnowledgeIndex(directory) as index:
        for key,text in DOCS.items():
            index.ingest(key,key,text.encode())
        prepared=time.perf_counter()
        if workload=="rag":
            from rag_plugin import retrieve as rank
            hits=rank(index,QUERY,None,list(DOCS))["hits"]
        else:
            hits=index.search(QUERY,5,permitted=list(DOCS))
        elapsed=time.perf_counter()-prepared
        return dict(indexMs=1000*(prepared-start),searchMs=1000*elapsed,
                    hits=[dict(id=h["source_id"],text=h["text"]) for h in hits[:3]])


def task(name, evidence):
    if not isinstance(name,str):
        raise BadRequest("benchmark-workload")
    if name in ("rag","mcp"):
        if (not isinstance(evidence,list) or len(evidence)!=3 or
            any(not isinstance(h,dict) or set(h)!={"id","text"} or not isinstance(h["id"],str)
                or h["id"] not in DOCS or DOCS[h["id"]]!=h["text"] for h in evidence)
            or len({h["id"] for h in evidence})!=3 or evidence[0]["id"]!="north"):
            raise BadRequest("benchmark-evidence")
        prompt=QUESTION+"\n\n"+"\n".join("["+h["id"]+"] "+h["text"] for h in evidence)
        budget=192
    elif name in CASES and evidence is None:
        prompt,budget=CASES[name]
    else:
        raise BadRequest("benchmark-workload")
    return [dict(role="system",content="You are a helpful assistant."),dict(role="user",content=prompt)],budget


def evidence_score(text):
    # Literal checks are reproducible. They do not grade semantic correctness.
    checks = dict(identifier=bool(re.search(r"\bJX7429\b",text,re.I)),
                  switchTime=bool(re.search(r"\b16:40\b",text)),
                  citation="[north]" in text.lower(),
                  noDistractors=not re.search(r"\b(LS9216|MT1583)\b",text,re.I))
    return dict(factChecks=sum(checks.values()),factsPassed=all(checks.values()),sourceChecks=checks)


def repetition(text):
    """Fraction of duplicate word four-grams, a warning rather than a quality score."""
    words=re.findall(r"\w+",text.casefold())
    if len(words)<16:
        return None
    grams=[tuple(words[i:i+4]) for i in range(len(words)-3)]
    return 1-len(set(grams))/len(grams)
