// SPDX-License-Identifier: EUPL-1.2
#![forbid(unsafe_code)]
//! Bounded GGUF v3 little-endian directory and supported tensor span validation.
pub mod decode;
pub mod llama;
pub mod tokenizer;
pub mod chat;
mod unicode_categories;
use std::{collections::{BTreeMap,BTreeSet}, io::{self, Read, Seek, SeekFrom}};
const MAX_DIRECTORY: u64 = 128 * 1024 * 1024;
const MAX_STRING: u64 = 1024 * 1024;
const MAX_ARRAY: u64 = 2_000_000;
const MAX_ENTRIES: u64 = 100_000;
fn invalid(message: &'static str) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, message)
}
struct Reader<R> { inner: R, end: u64, pos: u64, limit: u64 }
impl<R: Read + Seek> Reader<R> {
    fn new(mut inner: R) -> io::Result<Self> {
        let end = inner.seek(SeekFrom::End(0))?;
        inner.seek(SeekFrom::Start(0))?;
        Ok(Self {inner, end, pos:0, limit:end.min(MAX_DIRECTORY)})
    }
    fn bytes<const N: usize>(&mut self) -> io::Result<[u8;N]> {
        let next = self.pos.checked_add(N as u64).ok_or_else(||invalid("offset overflow"))?;
        if next > self.limit {return Err(invalid("directory limit or truncated data"));}
        let mut b=[0;N]; self.inner.read_exact(&mut b)?; self.pos=next; Ok(b)
    }
    fn u32(&mut self) -> io::Result<u32> { Ok(u32::from_le_bytes(self.bytes()?)) }
    fn u64(&mut self) -> io::Result<u64> { Ok(u64::from_le_bytes(self.bytes()?)) }
    fn skip(&mut self, n:u64) -> io::Result<()> {
        let next=self.pos.checked_add(n).ok_or_else(||invalid("offset overflow"))?;
        if next>self.limit {return Err(invalid("directory limit or truncated data"));}
        self.inner.seek(SeekFrom::Start(next))?; self.pos=next; Ok(())
    }
    fn string(&mut self) -> io::Result<String> {
        let n=self.u64()?;
        if n>MAX_STRING || n>self.limit-self.pos {return Err(invalid("string limit"));}
        let mut b=vec![0;n as usize];
        self.inner.read_exact(&mut b)?; self.pos+=n;
        String::from_utf8(b).map_err(|_|invalid("invalid UTF-8"))
    }
    fn skip_string(&mut self) -> io::Result<()> {
        let n=self.u64()?;
        if n>MAX_STRING {return Err(invalid("string limit"));}
        self.skip(n)
    }
    fn scalar_width(t:u32)->Option<u64> {
        match t {0|1|7=>Some(1),2|3=>Some(2),4|5|6=>Some(4),10..=12=>Some(8),_=>None}
    }
    fn skip_value(&mut self,t:u32)->io::Result<()> {
        if let Some(n)=Self::scalar_width(t) {return self.skip(n);}
        match t {
            8=>self.skip_string(),
            9=>{
                let element=self.u32()?;
                let count=self.u64()?;
                if count>MAX_ARRAY {return Err(invalid("array limit"));}
                if let Some(n)=Self::scalar_width(element) {
                    return self.skip(count.checked_mul(n).ok_or_else(||invalid("array overflow"))?);
                }
                if element!=8 {return Err(invalid("unsupported array element type"));}
                for _ in 0..count {self.skip_string()?;}
                Ok(())
            },
            _=>Err(invalid("unknown metadata type"))
        }
    }
}
#[derive(Debug,PartialEq,Eq)]
pub struct Tensor {pub name:String,pub dimensions:Vec<u64>,pub ggml_type:u32,pub offset:u64}
#[derive(Debug,PartialEq,Eq)]
pub enum LlamaValue { U32(u32), F32Bits(u32), String(String), Unsupported }
#[derive(Debug,PartialEq,Eq)]
pub enum TokenizerValue { Text(String), U32(u32), Bool(bool), Strings(Vec<String>), Integers(Vec<i32>) }
#[derive(Debug,PartialEq,Eq)]
pub struct Directory {
    pub tokenizer: BTreeMap<String, TokenizerValue>,
    pub llama: BTreeMap<String, LlamaValue>,
    pub architecture:Option<String>,pub alignment:u32,pub data_start:u64,
    pub metadata_count:u64,pub tensors:Vec<Tensor>,pub file_size:u64
}
/// Inspect the header and directory; call validate_spans before reading weights.
/// Neither function validates model architecture or tokenizer semantics.
pub fn inspect<R:Read+Seek>(source:R)->io::Result<Directory> {
    let mut r=Reader::new(source)?;
    if r.bytes::<4>()? != *b"GGUF" || r.u32()?!=3 {return Err(invalid("only GGUF v3 little-endian supported"));}
    let tensor_count=r.u64()?;
    let metadata_count=r.u64()?;
    if tensor_count>MAX_ENTRIES || metadata_count>MAX_ENTRIES {return Err(invalid("entry limit"));}
    let mut architecture=None;
    let mut alignment=32u32;
    let mut keys=BTreeSet::new();
    let mut llama=BTreeMap::new();
    let mut tokenizer=BTreeMap::new();
    for _ in 0..metadata_count {
        let key=r.string()?;
        if key.is_empty() || key.len()>1024 || !keys.insert(key.clone()) {return Err(invalid("invalid or duplicate metadata key"));}
        let t=r.u32()?;
        match key.as_str() {
            "general.architecture"=>{
                if t!=8 {return Err(invalid("architecture must be string"));}
                let a=r.string()?;
                if a.is_empty() || a.len()>128 {return Err(invalid("architecture length"));}
                architecture=Some(a);
            }
            "general.alignment"=>{
                if t!=4 {return Err(invalid("alignment must be uint32"));}
                alignment=r.u32()?;
                if alignment==0 || !alignment.is_power_of_two() || alignment>4096 {
                    return Err(invalid("invalid alignment"));
                }
            }
            "tokenizer.ggml.model"|"tokenizer.ggml.pre"=>{
                if t!=8{return Err(invalid("invalid tokenizer string type"));}
                tokenizer.insert(key,TokenizerValue::Text(r.string()?));
            },
            "tokenizer.ggml.bos_token_id"|"tokenizer.ggml.eos_token_id"=>{
                if t!=4{return Err(invalid("invalid tokenizer ID type"));}
                tokenizer.insert(key,TokenizerValue::U32(r.u32()?));
            },
            "tokenizer.ggml.add_bos_token"|"tokenizer.ggml.add_eos_token"=>{
                if t!=7{return Err(invalid("invalid tokenizer boolean type"));}
                let b=r.bytes::<1>()?[0];
                if b>1{return Err(invalid("invalid tokenizer boolean"));}
                tokenizer.insert(key,TokenizerValue::Bool(b==1));
            },
            "tokenizer.ggml.tokens"|"tokenizer.ggml.merges"|"tokenizer.ggml.token_type"=>{
                if t!=9{return Err(invalid("invalid tokenizer array type"));}
                let element=r.u32()?;let n=r.u64()?;
                if n>1_000_000{return Err(invalid("tokenizer array limit"));}
                if key=="tokenizer.ggml.token_type"{
                    if element!=5{return Err(invalid("invalid tokenizer type array"));}
                    let mut a=Vec::new();
                    a.try_reserve_exact(n as usize).map_err(|_|invalid("tokenizer allocation failed"))?;
                    for _ in 0..n{a.push(i32::from_le_bytes(r.bytes()?));}
                    tokenizer.insert(key,TokenizerValue::Integers(a));
                }else{
                    if element!=8{return Err(invalid("invalid tokenizer string array"));}
                    let mut a=Vec::new();let mut size=0usize;
                    a.try_reserve_exact(n as usize).map_err(|_|invalid("tokenizer allocation failed"))?;
                    for _ in 0..n{
                        let s=r.string()?;
                        size=size.checked_add(s.len()).ok_or_else(||invalid("tokenizer size overflow"))?;
                        if size>32*1024*1024{return Err(invalid("tokenizer string budget exceeded"));}
                        a.push(s);
                    }
                    tokenizer.insert(key,TokenizerValue::Strings(a));
                }
            },
            _ if key.starts_with("llama.")||key.starts_with("qwen3.")=>{
                let value=match t {4=>LlamaValue::U32(r.u32()?),6=>LlamaValue::F32Bits(r.u32()?),8=>LlamaValue::String(r.string()?),_=>{r.skip_value(t)?;LlamaValue::Unsupported}};
                llama.insert(key,value);
            },
            _=>r.skip_value(t)?
        }
    }
    let mut tensors=Vec::new();
    let mut names=BTreeSet::new();
    let mut offsets=BTreeSet::new();
    for _ in 0..tensor_count {
        let name=r.string()?;
        if name.is_empty() || name.len()>1024 || !names.insert(name.clone()) {return Err(invalid("invalid or duplicate tensor name"));}
        let n=r.u32()?;
        if !(1..=4).contains(&n) {return Err(invalid("tensor rank"));}
        let mut dimensions=Vec::new();
        let mut count=1u64;
        for _ in 0..n {
            let d=r.u64()?;
            if d==0 {return Err(invalid("zero tensor dimension"));}
            count=count.checked_mul(d).ok_or_else(||invalid("tensor dimension overflow"))?;
            dimensions.push(d);
        }
        let ggml_type=r.u32()?;
        let offset=r.u64()?;
        if offset%u64::from(alignment)!=0 || !offsets.insert(offset) {return Err(invalid("misaligned or duplicate tensor offset"));}
        tensors.push(Tensor{name,dimensions,ggml_type,offset});
    }
    let a=u64::from(alignment);
    let data_start=r.pos.checked_add(a-1).ok_or_else(||invalid("alignment overflow"))? & !(a-1);
    if data_start>r.end {return Err(invalid("missing data section"));}
    for tensor in &tensors {
        if tensor.offset>=r.end-data_start {return Err(invalid("tensor offset outside file"));}
    }
    if architecture.as_deref()==Some("qwen3"){
        if llama.keys().any(|k|k.starts_with("llama.")){return Err(invalid("mixed decoder metadata"));}
        llama=llama.into_iter().map(|(k,v)|(k.replacen("qwen3.","llama.",1),v)).collect();
    }
    Ok(Directory{tokenizer,llama,architecture,alignment,data_start,metadata_count,tensors,file_size:r.end})
}

/// Supported GGML block layouts (elements, bytes). Unknown types fail closed.
/// Quantization blocks are row-local; the first dimension must be divisible
/// by the block width. These sizes describe storage, not numerical validity.
fn block_layout(t:u32)->Option<(u64,u64)> {
    match t {
        0=>Some((1,4)), 1=>Some((1,2)),
        2=>Some((32,18)), 3=>Some((32,20)),
        6=>Some((32,22)), 7=>Some((32,24)),
        8=>Some((32,34)), 9=>Some((32,36)),
        10=>Some((256,84)), 11=>Some((256,110)),
        12=>Some((256,144)), 13=>Some((256,176)),
        14=>Some((256,210)), 15=>Some((256,292)),
        24=>Some((1,1)),25=>Some((1,2)),26=>Some((1,4)),
        27|28=>Some((1,8)),30=>Some((1,2)),
        _=>None
    }
}
#[derive(Debug,PartialEq,Eq)]
pub struct TensorSpan {pub tensor_index:usize,pub start:u64,pub len:u64}
/// Validate bounds, block geometry, alignment, overlap and aggregate payload
/// budget. This is a structural check only, not a license or execution check.
pub fn validate_spans(d:&Directory,budget:u64)->io::Result<Vec<TensorSpan>> {
    if d.alignment==0 || !d.alignment.is_power_of_two() || d.alignment>4096 ||
        d.data_start%u64::from(d.alignment)!=0 || d.data_start>d.file_size ||
        d.tensors.is_empty() || d.tensors.len()>MAX_ENTRIES as usize {
        return Err(invalid("invalid tensor directory"));
    }
    let mut spans=Vec::with_capacity(d.tensors.len());
    let mut total=0u64;
    for (tensor_index,t) in d.tensors.iter().enumerate() {
        let (block,bytes)=block_layout(t.ggml_type).ok_or_else(||invalid("unsupported GGML tensor type"))?;
        if !(1..=4).contains(&t.dimensions.len()) || t.dimensions.contains(&0) ||
            t.dimensions[0]%block!=0 || t.offset%u64::from(d.alignment)!=0 {
            return Err(invalid("invalid tensor block geometry or alignment"));
        }
        let mut len=(t.dimensions[0]/block).checked_mul(bytes).ok_or_else(||invalid("tensor size overflow"))?;
        for &dim in &t.dimensions[1..] {
            len=len.checked_mul(dim).ok_or_else(||invalid("tensor size overflow"))?;
        }
        let start=d.data_start.checked_add(t.offset).ok_or_else(||invalid("tensor offset overflow"))?;
        let end=start.checked_add(len).ok_or_else(||invalid("tensor end overflow"))?;
        if end>d.file_size {return Err(invalid("truncated tensor payload"));}
        total=total.checked_add(len).ok_or_else(||invalid("payload budget overflow"))?;
        if total>budget {return Err(invalid("payload exceeds budget"));}
        spans.push(TensorSpan{tensor_index,start,len});
    }
    spans.sort_unstable_by_key(|s|s.start);
    for pair in spans.windows(2) {
        if pair[0].start+pair[0].len>pair[1].start {return Err(invalid("overlapping tensor spans"));}
    }
    Ok(spans)
}
/// Read a validated tensor into a caller-budgeted buffer from the same
/// immutable source used for inspection. Recheck source length; caller must
/// prevent concurrent file replacement or mutation. No unsafe mmap yet.
pub fn read_tensor<R:Read+Seek>(source:&mut R,d:&Directory,index:usize,budget:u64)->io::Result<Vec<u8>> {
    let spans=validate_spans(d,u64::MAX)?;
    let span=spans.iter().find(|s|s.tensor_index==index).ok_or_else(||invalid("unknown tensor index"))?;
    if span.len>budget || span.len>isize::MAX as u64 {return Err(invalid("tensor read exceeds budget"));}
    if source.seek(SeekFrom::End(0))?!=d.file_size {return Err(invalid("source length changed"));}
    let len=usize::try_from(span.len).map_err(|_|invalid("tensor length exceeds address space"))?;
    let mut out=Vec::new();
    out.try_reserve_exact(len).map_err(|_|invalid("tensor allocation failed"))?;
    out.resize(len,0);
    source.seek(SeekFrom::Start(span.start))?;
    source.read_exact(&mut out)?;
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Cursor;
    fn u32v(b:&mut Vec<u8>,n:u32){b.extend(n.to_le_bytes());}
    fn u64v(b:&mut Vec<u8>,n:u64){b.extend(n.to_le_bytes());}
    fn string(b:&mut Vec<u8>,s:&str){u64v(b,s.len() as u64);b.extend(s.as_bytes());}
    fn fixture()->Vec<u8>{
        let mut b=b"GGUF".to_vec(); u32v(&mut b,3);u64v(&mut b,1);u64v(&mut b,2);
        string(&mut b,"general.architecture");u32v(&mut b,8);string(&mut b,"llama");
        string(&mut b,"general.alignment");u32v(&mut b,4);u32v(&mut b,32);
        string(&mut b,"weight");u32v(&mut b,2);u64v(&mut b,4);u64v(&mut b,4);
        u32v(&mut b,0);u64v(&mut b,0);
        let aligned=(b.len()+31)&!31;
        b.resize(aligned+64,0);b
    }
    #[test] fn valid_directory() {
        let d=inspect(Cursor::new(fixture())).unwrap();
        assert_eq!(d.architecture.as_deref(),Some("llama"));
        assert_eq!(d.tensors[0].dimensions,vec![4,4]);
        assert_eq!(d.data_start%32,0);
    }
    #[test] fn checked_payloads(){
        let b=fixture();
        let mut d=inspect(Cursor::new(&b)).unwrap();
        let spans=validate_spans(&d,64).unwrap();
        assert_eq!(spans[0].len,64);
        assert!(validate_spans(&d,63).is_err());
        assert_eq!(read_tensor(&mut Cursor::new(&b),&d,0,64).unwrap(),vec![0;64]);
        assert!(read_tensor(&mut Cursor::new(&b),&d,0,63).is_err());
        d.tensors.push(Tensor{name:"other".into(),dimensions:vec![4,4],ggml_type:0,offset:32});
        d.file_size+=64;
        assert!(validate_spans(&d,128).is_err());
        d.tensors.pop();
        d.tensors[0].ggml_type=12;
        assert!(validate_spans(&d,1024).is_err());
        d.tensors[0].dimensions=vec![256,2];
        d.file_size=d.data_start+288;
        assert_eq!(validate_spans(&d,288).unwrap()[0].len,288);
        d.file_size-=1;
        assert!(validate_spans(&d,288).is_err());
        d.tensors[0].ggml_type=u32::MAX;
        assert!(validate_spans(&d,u64::MAX).is_err());
    }
    #[test] fn malformed_headers(){
        let mut b=fixture();b[4]=2;assert!(inspect(Cursor::new(b)).is_err());
        let mut b=fixture();b[8..16].copy_from_slice(&u64::MAX.to_le_bytes());assert!(inspect(Cursor::new(b)).is_err());
        let mut b=fixture();b[24..32].copy_from_slice(&u64::MAX.to_le_bytes());assert!(inspect(Cursor::new(b)).is_err());
    }
    #[test] fn truncated_directory(){
        let b=fixture();
        for n in 0..b.len()-64 {assert!(inspect(Cursor::new(&b[..n])).is_err(),"accepted {n}");}
    }
}
