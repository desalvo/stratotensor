// SPDX-License-Identifier: EUPL-1.2
//! Restricted dense Llama GGUF export to a versioned FP32 reference stream.
use std::io::{self,Read,Seek,Write};
use std::collections::{BTreeMap,BTreeSet};
use crate::{Directory,LlamaValue,invalid,validate_spans,read_tensor,block_layout,decode::read_decoded};
#[derive(Debug)]
pub struct Plan {
    pub shape:[u32;7],pub theta:f32,pub epsilon:f32,pub tied:bool,
    pub ordered_indices:Vec<usize>,pub weight_bytes:u64
}
fn number(d:&Directory,key:&str)->io::Result<u32>{
    match d.llama.get(key){Some(LlamaValue::U32(v)) if *v>0=>Ok(*v),_=>Err(invalid("missing or invalid Llama dimension"))}
}
fn float(d:&Directory,key:&str,default:Option<f32>)->io::Result<f32>{
    let x=match d.llama.get(key){Some(LlamaValue::F32Bits(v))=>f32::from_bits(*v),None=>default.ok_or_else(||invalid("missing Llama floating parameter"))?,_=>return Err(invalid("invalid Llama floating parameter"))};
    if !x.is_finite()||x<=0.0{return Err(invalid("invalid Llama floating parameter"));}
    Ok(x)
}
fn optional_equal(d:&Directory,key:&str,want:u32)->io::Result<()>{
    if d.llama.contains_key(key)&&number(d,key)?!=want{return Err(invalid("unsupported Llama dimension override"));}
    Ok(())
}
pub fn plan(d:&Directory,context:u32,budget:u64)->io::Result<Plan>{
    plan_storage(d,context,budget,false)
}
pub fn plan_storage(d:&Directory,context:u32,budget:u64,packed:bool)->io::Result<Plan>{
    let qwen=packed&&d.architecture.as_deref()==Some("qwen3");
    if !qwen&&d.architecture.as_deref()!=Some("llama"){return Err(invalid("only dense llama architecture supported"));}
    validate_spans(d,u64::MAX)?;
    // Unknown architecture-specific metadata is rejected rather than ignored.
    for key in d.llama.keys(){
        if !matches!(key.as_str(),"llama.context_length"|"llama.embedding_length"|"llama.block_count"|
            "llama.feed_forward_length"|"llama.attention.head_count"|"llama.attention.head_count_kv"|
            "llama.attention.layer_norm_rms_epsilon"|"llama.rope.dimension_count"|"llama.rope.freq_base"|
            "llama.attention.key_length"|"llama.attention.value_length"|"llama.vocab_size"|
            "llama.rope.scaling.type"|"llama.rope.scaling.factor"|"llama.rope.scaling.original_context_length"|
            "llama.rope.scaling.finetuned"){
            return Err(io::Error::new(io::ErrorKind::InvalidData,format!("unsupported Llama metadata: {key}")));
        }
    }
    if let Some(v)=d.llama.get("llama.rope.scaling.type"){
        if v!=&LlamaValue::String("none".into()){return Err(invalid("RoPE scaling unsupported"));}
    }
    if d.llama.contains_key("llama.rope.scaling.factor")&&float(d,"llama.rope.scaling.factor",None)?!=1.0{
        return Err(invalid("RoPE scaling unsupported"));
    }
    if d.llama.contains_key("llama.rope.scaling.original_context_length")||d.llama.contains_key("llama.rope.scaling.finetuned"){
        return Err(invalid("RoPE scaling metadata unsupported"));
    }
    let h=number(d,"llama.embedding_length")?;
    let heads=number(d,"llama.attention.head_count")?;
    let kv=if d.llama.contains_key("llama.attention.head_count_kv"){number(d,"llama.attention.head_count_kv")?}else{heads};
    let layers=number(d,"llama.block_count")?;
    let ff=number(d,"llama.feed_forward_length")?;
    let max_context=number(d,"llama.context_length")?;
    if h>32768||ff>131072||heads>256||kv>heads||layers>256||h%heads!=0||heads%kv!=0||h/heads%2!=0||
        context==0||context>max_context||context>32768{return Err(invalid("unsupported Llama shape or context"));}
    if qwen&&(h,heads,kv,layers,ff)!=(2560,32,8,36,9728){return Err(invalid("unsupported Qwen3 shape"));}
    let dim=if qwen{128}else{h/heads};let kv_width=kv*dim;
    for key in ["llama.rope.dimension_count","llama.attention.key_length","llama.attention.value_length"]{optional_equal(d,key,dim)?;}
    let theta=float(d,"llama.rope.freq_base",Some(10000.0))?;
    let epsilon=float(d,"llama.attention.layer_norm_rms_epsilon",None)?;
    if theta<=1.0{return Err(invalid("invalid RoPE frequency"));}
    let index:BTreeMap<&str,usize>=d.tensors.iter().enumerate().map(|(i,t)|(t.name.as_str(),i)).collect();
    if index.len()!=d.tensors.len(){return Err(invalid("duplicate tensor name"));}
    let emb=index.get("token_embd.weight").ok_or_else(||invalid("missing embedding"))?;
    let ed=&d.tensors[*emb].dimensions;
    if ed.len()!=2||ed[0]!=u64::from(h)||ed[1]==0||ed[1]>1_000_000{return Err(invalid("invalid embedding shape"));}
    let vocab=ed[1] as u32;
    optional_equal(d,"llama.vocab_size",vocab)?;
    let tied=!index.contains_key("output.weight");
    let mut order=Vec::new();let mut used=BTreeSet::new();let mut total=0u64;
    let mut take=|name:&str,dims:&[u32]|->io::Result<()>{
        let i=*index.get(name).ok_or_else(||io::Error::new(io::ErrorKind::InvalidData,format!("missing tensor {name}")))?;
        let t=&d.tensors[i];
        if !matches!(t.ggml_type,0|1|2|3|6|7|8|12|13|14|30)||!t.dimensions.iter().copied().eq(dims.iter().map(|&x|u64::from(x)))||!used.insert(i){
            return Err(io::Error::new(io::ErrorKind::InvalidData,format!("unsupported shape/type for {name}")));
        }
        let bytes=dims.iter().try_fold(4u64,|acc,&v|acc.checked_mul(u64::from(v))).ok_or_else(||invalid("weight size overflow"))?;
        let bytes=if packed && dims.len()==2{
            let (width,block)=block_layout(t.ggml_type).ok_or_else(||invalid("unknown block type"))?;
            (bytes/4/width).checked_mul(block).ok_or_else(||invalid("packed size overflow"))?
        }else{bytes};
        total=total.checked_add(bytes).ok_or_else(||invalid("weight size overflow"))?;
        if total>budget{return Err(invalid("weight budget exceeded"));}
        order.push(i);Ok(())
    };
    take("token_embd.weight",&[h,vocab])?;
    take("output_norm.weight",&[h])?;
    if !tied{take("output.weight",&[h,vocab])?;}
    for l in 0..layers{
        for (suffix,dims) in [
            ("attn_norm.weight",vec![h]),("attn_q.weight",vec![h,heads*dim]),
            ("attn_k.weight",vec![h,kv_width]),("attn_v.weight",vec![h,kv_width]),
            ("attn_output.weight",vec![heads*dim,h]),("ffn_norm.weight",vec![h]),
            ("ffn_gate.weight",vec![h,ff]),("ffn_up.weight",vec![h,ff]),
            ("ffn_down.weight",vec![ff,h])]{
            take(&format!("blk.{l}.{suffix}"),&dims)?;
        }
        if qwen{
            take(&format!("blk.{l}.attn_q_norm.weight"),&[dim])?;
            take(&format!("blk.{l}.attn_k_norm.weight"),&[dim])?;
        }
    }
    if used.len()!=index.len(){return Err(invalid("unexpected tensor (bias, rope override or other unsupported architecture)"));}
    let cache=u64::from(context).checked_mul(u64::from(kv_width)).and_then(|v|v.checked_mul(u64::from(layers))).and_then(|v|v.checked_mul(8)).ok_or_else(||invalid("cache size overflow"))?;
    if cache>budget-total{return Err(invalid("persistent KV budget exceeded"));}
    Ok(Plan{shape:[vocab,h,heads,kv,ff,layers,context],theta,epsilon,tied,ordered_indices:order,weight_bytes:total})
}
/// Writes a local temporary reference stream, not a standardized model format.
/// Caller owns publication, cleanup and digest/provenance checks.
pub fn export<R:Read+Seek,W:Write>(source:&mut R,d:&Directory,context:u32,budget:u64,out:&mut W)->io::Result<Plan>{
    export_storage(source,d,context,budget,out,false)
}
pub fn export_storage<R:Read+Seek,W:Write>(source:&mut R,d:&Directory,context:u32,budget:u64,out:&mut W,packed:bool)->io::Result<Plan>{
    let p=plan_storage(d,context,budget,packed)?;
    let qwen=d.architecture.as_deref()==Some("qwen3");
    out.write_all(if qwen{b"STRDEC3\0"}else if packed{b"STRDEC2\0"}else{b"STRDEC1\0"})?;
    for v in p.shape{out.write_all(&v.to_le_bytes())?;}
    out.write_all(&p.theta.to_le_bytes())?;out.write_all(&p.epsilon.to_le_bytes())?;
    out.write_all(&u32::from(p.tied).to_le_bytes())?;
    if qwen{out.write_all(&128u32.to_le_bytes())?;}
    for &i in &p.ordered_indices{
        if packed{
            let t=&d.tensors[i];
            let raw=read_tensor(source,d,i,512*1024*1024)?;
            out.write_all(&t.ggml_type.to_le_bytes())?;
            out.write_all(&raw)?;
            continue;
        }
        let weights=read_decoded(source,d,i,512*1024*1024)?;
        let mut bytes=[0u8;16384];
        for chunk in weights.chunks(4096){
            for (j,&v) in chunk.iter().enumerate(){bytes[j*4..j*4+4].copy_from_slice(&v.to_le_bytes());}
            out.write_all(&bytes[..chunk.len()*4])?;
        }
    }
    Ok(p)
}
