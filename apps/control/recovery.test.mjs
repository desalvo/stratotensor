// SPDX-License-Identifier: EUPL-1.2
import {execFileSync} from "node:child_process";
import test from "node:test";

test("document rendering, format structure and literal spreadsheet cells",()=>{
  execFileSync("/usr/bin/python3",["-B","tests/test_documents.py"],{timeout:30000});
});
test("encrypted store recovery, audit continuity, migration, tamper and access checks",()=>{
  execFileSync("/usr/bin/python3",["-B","tests/test_workspace.py"],{timeout:150000});
  execFileSync("/usr/bin/python3",["-B","tests/test_recovery.py"],{timeout:150000});
});
