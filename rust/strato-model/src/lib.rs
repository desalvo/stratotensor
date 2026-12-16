// SPDX-License-Identifier: EUPL-1.2
#![forbid(unsafe_code)]
//! Bounded GGUF v3 little-endian directory inspection, not a weight loader.
use std::{collections::BTreeSet, io::{self, Read, Seek, SeekFrom}};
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
pub struct Directory {
    pub architecture:Option<String>,pub alignment:u32,pub data_start:u64,
    pub metadata_count:u64,pub tensors:Vec<Tensor>,pub file_size:u64
}
/// Inspect only header and tensor directory. Tensor type/storage lengths,
/// overlapping spans, tokenizer metadata, and architecture are NOT qualified
/// here. Do not execute or map weights on the basis of this result.
pub fn inspect<R:Read+Seek>(source:R)->io::Result<Directory> {
    let mut r=Reader::new(source)?;
    if r.bytes::<4>()? != *b"GGUF" || r.u32()?!=3 {return Err(invalid("only GGUF v3 little-endian supported"));}
    let tensor_count=r.u64()?;
    let metadata_count=r.u64()?;
    if tensor_count>MAX_ENTRIES || metadata_count>MAX_ENTRIES {return Err(invalid("entry limit"));}
    let mut architecture=None;
    let mut alignment=32u32;
    let mut keys=BTreeSet::new();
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
    Ok(Directory{architecture,alignment,data_start,metadata_count,tensors,file_size:r.end})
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
