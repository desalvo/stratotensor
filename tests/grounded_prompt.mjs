// SPDX-License-Identifier: EUPL-1.2
// Use the browser's real request builder on the fixed public corpus.
import {readFileSync} from "node:fs";
import {ragPrompt,sourceRequest,evidencePolicy} from "../apps/web/knowledge-session.mjs";
const {question,hits}=JSON.parse(readFileSync(0,"utf8"));
const managed=sourceRequest([],ragPrompt(question,hits),192);
if(managed.messages[0].content!==evidencePolicy)throw Error("unexpected Studio policy");
process.stdout.write(JSON.stringify(managed.messages));
