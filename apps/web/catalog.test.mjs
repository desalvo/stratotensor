// SPDX-License-Identifier: EUPL-1.2
import test from "node:test";
import assert from "node:assert/strict";
import {hfSearchUrl,hfRepoUrl,hfDownloadUrl,normalizeModel,sources} from "./catalog.mjs";
test("browse and search fixed source",()=>{const u=hfSearchUrl("a&limit=999","gguf","downloads");assert.equal(u.origin,"https://huggingface.co");assert.equal(u.searchParams.get("limit"),"30");assert.equal(u.searchParams.get("search"),"a&limit=999");assert.equal(hfSearchUrl("","","likes").searchParams.has("search"),false);});
test("reject unsafe paths and pin revision",()=>{for(const id of ["../evil","https://evil.test","a/../b","a//b"])assert.throws(()=>hfRepoUrl(id));assert.throws(()=>hfDownloadUrl("a/b","main","x.gguf"));assert.throws(()=>hfDownloadUrl("a/b","a".repeat(40),"../x.gguf"));assert.equal(hfDownloadUrl("a/b","a".repeat(40),"folder/model.gguf").origin,"https://huggingface.co");});
test("catalog metadata and modes",()=>{assert.equal(normalizeModel({id:"a/b",tags:["license:apache-2.0","gguf"]}).license,"apache-2.0");assert.equal(normalizeModel({id:"https://bad"}),null);assert.equal(sources.registry.mode,"planned");assert.equal(sources.ollama.mode,"external");});
