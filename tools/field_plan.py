# SPDX-License-Identifier: EUPL-1.2
"""Request-local projection of a caller-approved text snapshot plus free prompts."""
import hashlib
import re


class FieldPlan:
    """Compile literal text and {unsigned_integer} fields once in trusted code."""

    def __init__(self, template):
        if type(template) is not str or not 1 <= len(template) <= 65536:
            raise ValueError("invalid template length")
        parts = re.split(r"\{([a-z][a-z0-9_]{0,47})\}", template)
        fields, literals = parts[1::2], parts[::2]
        if not 1 <= len(fields) <= 64 or len(set(fields)) != len(fields):
            raise ValueError("unknown or duplicate fields")
        if any("{" in s or "}" in s for s in literals):
            raise ValueError("malformed field")
        if any(not s for s in literals[1:-1]) or any(s[:1] in "0123456789" for s in literals[1:] if s):
            raise ValueError("ambiguous delimiter")
        self._fields, self._literals = tuple(fields), tuple(literals)

    def project(self, source, approved_sha256):
        if type(source) is not str or not 1 <= len(source) <= 65536:
            raise ValueError("source length")
        digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
        if type(approved_sha256) is not str or approved_sha256 != digest:
            raise ValueError("unapproved snapshot")
        # Single forward scan. Never interpret incoming text as a pattern.
        pos, results = 0, {}
        for literal, name in zip(self._literals[:-1], self._fields, strict=True):
            if not source.startswith(literal, pos):
                raise ValueError("source mismatch")
            start = pos = pos + len(literal)
            while pos < len(source) and "0" <= source[pos] <= "9":
                pos += 1
            if not 1 <= pos-start <= 9 or (pos-start > 1 and source[start] == "0"):
                raise ValueError("invalid integer")
            results[name] = dict(field=name, value=int(source[start:pos]), sha256=digest,
                                 start=start, end=pos, unit="unicode-code-points", generated_tokens=0)
        if source[pos:] != self._literals[-1]:
            raise ValueError("trailing source mismatch")
        return results

    def execute(self, source, approved_sha256, requests, worker=None, limit=8):
        """One principal and snapshot. Strings select fields, ID lists request generation."""
        if (type(requests) is not list or not 1 <= len(requests) <= 16 or
                type(limit) is not int or not 1 <= limit <= 256):
            raise ValueError("invalid group")
        values = self.project(source, approved_sha256)
        pending, indices, rows = [], [], [None]*len(requests)
        for i, request in enumerate(requests):
            if type(request) is str and request in values:
                rows[i] = values[request].copy()
            elif (type(request) is list and 1 <= len(request) <= 65536 and
                  all(type(t) is int and 0 <= t < 2**32 for t in request)):
                pending.append(request)
                indices.append(i)
            else:
                raise ValueError("invalid field or prompt")
        if pending:
            if worker is None or limit*len(pending) > 1024:
                raise ValueError("invalid generation budget or missing worker")
            branches = worker.branches(pending, limit)["branches"]
            if len(branches) != len(pending):
                raise RuntimeError("incomplete branch response")
            for i, branch in zip(indices, branches, strict=True):
                ids = branch["tokens"]
                if not 1 <= len(ids) <= limit:
                    raise RuntimeError("invalid token count")
                rows[i] = dict(tokens=ids, generated_tokens=len(ids))
        return rows
