// SPDX-License-Identifier: EUPL-1.2
//! Validated dense Llama and Qwen3 GGUF export to local decoder streams.
use std::io::{self,Read,Seek,SeekFrom,Write};
use std::collections::{BTreeMap,BTreeSet};
use crate::{Directory,LlamaValue,invalid,validate_spans,block_layout,decode::read_decoded};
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
    validate_spans(d,u64::MAX)?;
    plan_validated(d,context,budget,packed)
}
fn plan_validated(d:&Directory,context:u32,budget:u64,packed:bool)->io::Result<Plan>{
    let qwen=packed&&d.architecture.as_deref()==Some("qwen3");
    if !qwen&&d.architecture.as_deref()!=Some("llama"){return Err(invalid("only dense llama architecture supported"));}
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
    if qwen && !matches!((h,heads,kv,layers,ff),
        (2560,32,8,36,9728) | (4096,32,8,36,12288) |
        (5120,40,8,40,17408) | (5120,64,8,64,25600)) {
        return Err(invalid("unsupported Qwen3 shape"));
    }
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
    if qwen && h > 2560 && (tied || vocab != 151936) {
        return Err(invalid("invalid large Qwen3 head"));
    }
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
    export_layout(source,d,context,budget,out,if packed {Storage::Packed} else {Storage::Fp32})
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Storage {
    Fp32,
    Packed,
    /// Matrices reference the same immutable GGUF used for inspection.
    /// Norms retain their inline GGML type and packed bytes.
    PackedIndex,
}

pub fn export_layout<R:Read+Seek,W:Write>(source:&mut R,d:&Directory,context:u32,budget:u64,out:&mut W,storage:Storage)->io::Result<Plan>{
    let packed=storage!=Storage::Fp32;
    let mut spans=validate_spans(d,u64::MAX)?;
    let p=plan_validated(d,context,budget,packed)?;
    if source.seek(SeekFrom::End(0))? != d.file_size {
        return Err(invalid("source length changed"));
    }
    let qwen=d.architecture.as_deref()==Some("qwen3");
    out.write_all(match storage {
        Storage::Fp32 => b"STRDEC1\0",
        Storage::Packed => if qwen {b"STRDEC3\0"} else {b"STRDEC2\0"},
        Storage::PackedIndex => if qwen {b"STRIDX3\0"} else {b"STRIDX2\0"},
    })?;
    for v in p.shape{out.write_all(&v.to_le_bytes())?;}
    out.write_all(&p.theta.to_le_bytes())?;out.write_all(&p.epsilon.to_le_bytes())?;
    out.write_all(&u32::from(p.tied).to_le_bytes())?;
    if qwen{out.write_all(&128u32.to_le_bytes())?;}
    // Reuse a single index for the whole export. Do not materialize the
    // vocabulary matrix (over 512 MiB on the larger untied Qwen3 heads).
    spans.sort_unstable_by_key(|s|s.tensor_index);
    let mut buffer = vec![0u8; match storage {
        Storage::Fp32 => 0, Storage::Packed => 1024 * 1024, Storage::PackedIndex => 16 * 1024,
    }];
    for &i in &p.ordered_indices{
        if packed{
            let t=&d.tensors[i];
            let span = &spans[i];
            out.write_all(&t.ggml_type.to_le_bytes())?;
            if storage==Storage::PackedIndex && t.dimensions.len()==2 {
                out.write_all(&span.start.to_le_bytes())?;
                out.write_all(&span.len.to_le_bytes())?;
                continue;
            }
            source.seek(SeekFrom::Start(span.start))?;
            let mut left = span.len;
            while left != 0 {
                let n = left.min(buffer.len() as u64) as usize;
                source.read_exact(&mut buffer[..n])?;
                out.write_all(&buffer[..n])?;
                left -= n as u64;
            }
            continue;
        }
        let weights=read_decoded(source,d,i,512*1024*1024)?;
        let mut bytes=[0u8;16384];
        for chunk in weights.chunks(4096){
            for (j,&v) in chunk.iter().enumerate(){bytes[j*4..j*4+4].copy_from_slice(&v.to_le_bytes());}
            out.write_all(&bytes[..chunk.len()*4])?;
        }
    }
    if source.seek(SeekFrom::End(0))? != d.file_size {
        return Err(invalid("source length changed"));
    }
    Ok(p)
}

#[cfg(test)]
mod dense_tests {
    use super::*;
    use crate::Tensor;
    use std::io::Cursor;

    // A real GGUF header, out-of-order tensors, padding, Q8_0 and FP16.
    fn tiny_gguf() -> Vec<u8> {
        fn string(v:&mut Vec<u8>, s:&str) {
            v.extend((s.len() as u64).to_le_bytes());
            v.extend(s.as_bytes());
        }
        let rows=[
            ("blk.0.ffn_down.weight",32), ("blk.0.ffn_norm.weight",1),
            ("blk.0.attn_q.weight",32), ("blk.0.attn_k.weight",32),
            ("blk.0.attn_v.weight",32), ("blk.0.attn_output.weight",32),
            ("blk.0.ffn_gate.weight",32), ("blk.0.ffn_up.weight",32),
            ("blk.0.attn_norm.weight",1), ("output_norm.weight",1),
            ("token_embd.weight",7),
        ];
        let mut bytes=b"GGUF".to_vec();
        bytes.extend(3u32.to_le_bytes());
        bytes.extend((rows.len() as u64).to_le_bytes());
        bytes.extend(7u64.to_le_bytes());
        string(&mut bytes,"general.architecture");
        bytes.extend(8u32.to_le_bytes());
        string(&mut bytes,"llama");
        for (key,value) in [("embedding_length",32u32),("attention.head_count",1),
                            ("block_count",1),("feed_forward_length",32),("context_length",64),
                            ("attention.layer_norm_rms_epsilon",1e-5f32.to_bits())] {
            string(&mut bytes,&format!("llama.{key}"));
            bytes.extend(if key.ends_with("epsilon"){6u32}else{4}.to_le_bytes());
            bytes.extend(value.to_le_bytes());
        }
        let mut payload=Vec::new();
        for (i,(name,n)) in rows.into_iter().enumerate() {
            let matrix=n!=1;
            string(&mut bytes,name);
            bytes.extend((1+u32::from(matrix)).to_le_bytes());
            bytes.extend(32u64.to_le_bytes());
            if matrix {bytes.extend((n as u64).to_le_bytes());}
            bytes.extend(if matrix {8u32}else{1}.to_le_bytes());
            payload.resize((payload.len()+31)&!31,0);
            bytes.extend((payload.len() as u64).to_le_bytes());
            payload.resize(payload.len()+if matrix {34*n}else{64},i as u8+1);
        }
        bytes.resize((bytes.len()+31)&!31,0);
        bytes.extend(payload);
        bytes
    }

    #[test]
    fn packed_index_round_trips_source_and_packed_stream() {
        let mut source=Cursor::new(tiny_gguf());
        let d=crate::inspect(&mut source).unwrap();
        let mut inline=Vec::new();
        let mut index=Vec::new();
        let full=export_storage(&mut source,&d,16,1<<20,&mut inline,true).unwrap();
        let plan=export_layout(&mut source,&d,16,1<<20,&mut index,Storage::PackedIndex).unwrap();
        assert_eq!(plan.weight_bytes,full.weight_bytes);
        assert_eq!(&index[..8],b"STRIDX2\0");
        assert_eq!(&inline[..8],b"STRDEC2\0");
        assert_eq!(&index[8..48],&inline[8..48]);
        let (mut pos,mut raw)=(48,48);
        for &i in &plan.ordered_indices {
            let t=&d.tensors[i];
            assert_eq!(&index[pos..pos+4],&t.ggml_type.to_le_bytes());
            assert_eq!(&index[pos..pos+4],&inline[raw..raw+4]);
            pos+=4;
            raw+=4;
            let start=(d.data_start+t.offset) as usize;
            let len=if t.dimensions.len()==2 {
                let len=34*t.dimensions[1] as usize;
                assert_eq!(&index[pos..pos+8],&(start as u64).to_le_bytes());
                assert_eq!(&index[pos+8..pos+16],&(len as u64).to_le_bytes());
                pos+=16;
                len
            } else {
                assert_eq!(&index[pos..pos+64],&inline[raw..raw+64]);
                pos+=64;
                64
            };
            assert_eq!(&inline[raw..raw+len],&source.get_ref()[start..start+len]);
            raw+=len;
        }
        assert_eq!((pos,raw),(index.len(),inline.len()));
    }

    #[test]
    fn packed_index_rejects_bad_spans_source_and_budget_before_output() {
        let mut source=Cursor::new(tiny_gguf());
        let mut d=crate::inspect(&mut source).unwrap();
        let reject=|src:&mut Cursor<Vec<u8>>,d:&Directory,budget| {
            let mut out=Vec::new();
            assert!(export_layout(src,d,16,budget,&mut out,Storage::PackedIndex).is_err());
            assert!(out.is_empty());
        };
        let plan=plan_storage(&d,16,1<<20,true).unwrap();
        reject(&mut source,&d,plan.weight_bytes+16*32*8-1);
        source.get_mut().push(0);
        reject(&mut source,&d,u64::MAX);
        source.get_mut().truncate(d.file_size as usize-1);
        reject(&mut source,&d,u64::MAX);
        source.get_mut().push(0);
        for offset in [1,d.tensors[1].offset,d.file_size.next_multiple_of(32),u64::MAX-31] {
            d.tensors[0].offset=offset;
            reject(&mut source,&d,u64::MAX);
        }
    }

    // Real matrix dimensions and offsets, without allocating the underlying weights.
    fn directory(h: u32, heads: u32, layers: u32, ff: u32) -> Directory {
        let mut llama = BTreeMap::new();
        for (k,v) in [("embedding_length",h),("attention.head_count",heads),
            ("attention.head_count_kv",8),("block_count",layers),("feed_forward_length",ff),
            ("attention.key_length",128),("context_length",40960)] {
            llama.insert(format!("llama.{k}"),LlamaValue::U32(v));
        }
        llama.insert("llama.attention.layer_norm_rms_epsilon".into(),
                     LlamaValue::F32Bits(1e-6f32.to_bits()));
        let mut tensors = vec![];
        let mut offset = 0u64;
        let mut add = |name:String, width:u32, rows:u32, kind:u32| {
            let mut dimensions=vec![u64::from(width)];
            if rows>1 { dimensions.push(u64::from(rows)); }
            tensors.push(Tensor{name,dimensions,offset,ggml_type:kind});
            let (block,bytes)=block_layout(kind).unwrap();
            offset+=u64::from(width)/block*bytes*u64::from(rows);
        };
        add("token_embd.weight".into(),h,151936,12);
        add("output_norm.weight".into(),h,1,0);
        add("output.weight".into(),h,151936,14);
        for i in 0..layers {
            for (key,w,r) in [("attn_norm",h,1), ("attn_q",h,heads*128),
                              ("attn_k",h,1024), ("attn_v",h,1024),
                              ("attn_output",heads*128,h), ("ffn_norm",h,1),
                              ("ffn_gate",h,ff), ("ffn_up",h,ff), ("ffn_down",ff,h),
                              ("attn_q_norm",128,1), ("attn_k_norm",128,1)] {
                add(format!("blk.{i}.{key}.weight"),w,r,if r==1 {0} else {12});
            }
        }
        Directory{tokenizer:BTreeMap::new(),llama,architecture:Some("qwen3".into()),
                  alignment:32,data_start:0,metadata_count:8,tensors,file_size:offset}
    }

    #[test]
    fn packed_index_large_qwen_reads_only_norms_and_retains_u64_offsets() {
        // Simulate the 32B file with a reader that refuses matrix access.
        struct Norms {
            end:u64,
            pos:u64,
            allowed:BTreeMap<u64,u64>,
        }
        impl Seek for Norms {
            fn seek(&mut self, to:SeekFrom)->io::Result<u64> {
                self.pos=match to {
                    SeekFrom::End(0)=>self.end,
                    SeekFrom::Start(pos)=>pos,
                    _=>return Err(invalid("unexpected seek")),
                };
                Ok(self.pos)
            }
        }
        impl Read for Norms {
            fn read(&mut self, buf:&mut [u8])->io::Result<usize> {
                let len=self.allowed.remove(&self.pos).ok_or_else(||invalid("matrix read"))?;
                let n=len.min(buf.len() as u64);
                self.pos+=n;
                if n<len {self.allowed.insert(self.pos,len-n);}
                buf[..n as usize].fill(0);
                Ok(n as usize)
            }
        }
        let d=directory(5120,64,64,25600);
        let allowed=d.tensors.iter().filter(|t|t.dimensions.len()==1)
            .map(|t|(t.offset,4*t.dimensions[0])).collect();
        let mut source=Norms{end:d.file_size,pos:0,allowed};
        let mut index=Vec::new();
        let p=export_layout(&mut source,&d,4096,22u64<<30,&mut index,Storage::PackedIndex).unwrap();
        assert!(source.allowed.is_empty());
        assert_eq!(&index[..8],b"STRIDX3\0");
        assert_eq!(&index[48..52],&128u32.to_le_bytes());
        assert_eq!(p.weight_bytes,d.file_size);
        let mut pos=52;
        let mut above_4gib=0;
        for i in p.ordered_indices {
            let t=&d.tensors[i];
            assert_eq!(&index[pos..pos+4],&t.ggml_type.to_le_bytes());
            pos+=4;
            if t.dimensions.len()==2 {
                assert_eq!(&index[pos..pos+8],&t.offset.to_le_bytes());
                if t.offset>u32::MAX as u64 {above_4gib+=1;}
                pos+=16;
            } else {
                pos+=4*t.dimensions[0] as usize;
            }
        }
        assert!(above_4gib>0);
        assert_eq!(pos,index.len());
        assert!(index.len()<3*1024*1024);
    }

    #[test]
    fn large_qwen_capacity_and_shard_bounds() {
        for (h,heads,layers,ff,gib) in [(4096,32,36,12288,6u64),
                                        (5120,40,40,17408,10),(5120,64,64,25600,22)] {
            let mut d=directory(h,heads,layers,ff);
            let budget = d.file_size+4096*8*128*8*u64::from(layers);
            let p=plan_storage(&d,4096,budget,true).unwrap();
            assert_eq!(p.weight_bytes,d.file_size);
            assert!(d.file_size > 1u64<<32 && budget <= gib<<30);
            assert_eq!(p.ordered_indices.len(),d.tensors.len());
            assert!(plan_storage(&d,4096,budget-1,true).is_err());
            assert!(plan_storage(&d,4096,budget,false).is_err());
            d.file_size-=1;
            assert!(plan_storage(&d,4096,budget,true).is_err());
            d.file_size+=1;
            d.tensors.remove(2);
            assert!(plan_storage(&d,4096,budget,true).is_err());
        }
    }

    #[test]
    fn reject_other_qwen_shapes() {
        let d=directory(4096,32,35,12288);
        assert!(plan_storage(&d,128,6u64<<30,true).is_err());
    }
}
