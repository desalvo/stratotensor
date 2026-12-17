# SPDX-License-Identifier: EUPL-1.2
"""Optional retrieval extension. Loaded on demand by the Knowledge adapter."""
API = 1
USES_KNOWLEDGE = True


def retrieve(index, query, source_id, permitted):
    return {"hits": index.search(query, 5, source_id=source_id, permitted=sorted(permitted))}
