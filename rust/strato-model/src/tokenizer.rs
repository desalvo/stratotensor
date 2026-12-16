// SPDX-License-Identifier: EUPL-1.2
//! Restricted byte-level BPE reference. No arbitrary model chat templates.
use std::{collections::{HashMap,HashSet},io};
use crate::{Directory,TokenizerValue,invalid};
pub struct ByteBpe {
    vocab:Vec<String>, ids:HashMap<String,u32>, merges:HashMap<(u32,u32),(usize,u32)>,
    bytes:[char;256], inverse:HashMap<char,u8>, special:HashSet<u32>,
    pub bos:Option<u32>,pub eos:Option<u32>,pub add_bos:bool, split_digits:bool,
}
fn strings<'a>(d:&'a Directory,key:&str)->io::Result<&'a [String]>{
    match d.tokenizer.get(key){Some(TokenizerValue::Strings(x))=>Ok(x),_=>Err(invalid("missing tokenizer array"))}
}
fn text<'a>(d:&'a Directory,key:&str)->io::Result<&'a str>{
    match d.tokenizer.get(key){Some(TokenizerValue::Text(x))=>Ok(x),_=>Err(invalid("missing tokenizer metadata"))}
}
fn alphabet()->[char;256]{
    let mut out=['\0';256];let mut next=256;
    for b in 0..=255u32{
        let n=if (33..=126).contains(&b)||(161..=172).contains(&b)||(174..=255).contains(&b){b}else{let n=next;next+=1;n};
        out[b as usize]=char::from_u32(n).expect("fixed byte alphabet");
    }
    out
}
impl ByteBpe{
    pub fn from_directory(d:&Directory)->io::Result<Self>{
        if text(d,"tokenizer.ggml.model")?!="gpt2"||!matches!(text(d,"tokenizer.ggml.pre")?,"gpt-2"|"smollm"){
            return Err(invalid("unsupported tokenizer/pretokenizer"));
        }
        let split_digits=text(d,"tokenizer.ggml.pre")?=="smollm";
        let vocab=strings(d,"tokenizer.ggml.tokens")?.to_vec();
        let types=match d.tokenizer.get("tokenizer.ggml.token_type"){
            Some(TokenizerValue::Integers(x)) if x.len()==vocab.len()=>x,
            _=>return Err(invalid("missing or mismatched token types"))
        };
        let mut ids=HashMap::new();let mut special=HashSet::new();
        for (i,s) in vocab.iter().enumerate(){
            if s.is_empty()||ids.insert(s.clone(),i as u32).is_some(){return Err(invalid("duplicate or empty token"));}
            if types[i]!=1{special.insert(i as u32);}
        }
        let bytes=alphabet();let inverse=bytes.iter().enumerate().map(|(i,&c)|(c,i as u8)).collect();
        for c in bytes{let id=ids.get(&c.to_string()).ok_or_else(||invalid("missing byte token"))?;if special.contains(id){return Err(invalid("special byte token"));}}
        let mut merges=HashMap::new();
        for (rank,m) in strings(d,"tokenizer.ggml.merges")?.iter().enumerate(){
            let (a,b)=m.split_once(' ').ok_or_else(||invalid("invalid BPE merge"))?;
            if a.is_empty()||b.is_empty()||b.contains(' '){return Err(invalid("invalid BPE merge"));}
            let (x,y,z)=(*ids.get(a).ok_or_else(||invalid("unknown merge token"))?,*ids.get(b).ok_or_else(||invalid("unknown merge token"))?,*ids.get(&format!("{a}{b}")).ok_or_else(||invalid("missing merged token"))?);
            if special.contains(&x)||special.contains(&y)||special.contains(&z)||merges.insert((x,y),(rank,z)).is_some(){return Err(invalid("invalid merge rule"));}
        }
        let id=|k:&str|->io::Result<Option<u32>>{match d.tokenizer.get(k){None=>Ok(None),Some(TokenizerValue::U32(v)) if (*v as usize)<vocab.len()=>Ok(Some(*v)),_=>Err(invalid("invalid special token ID"))}};
        let bos=id("tokenizer.ggml.bos_token_id")?;let eos=id("tokenizer.ggml.eos_token_id")?;
        let add_bos=matches!(d.tokenizer.get("tokenizer.ggml.add_bos_token"),Some(TokenizerValue::Bool(true)));
        if add_bos&&bos.is_none(){return Err(invalid("missing BOS"));}
        if matches!(d.tokenizer.get("tokenizer.ggml.add_eos_token"),Some(TokenizerValue::Bool(true))){return Err(invalid("automatic EOS unsupported"));}
        Ok(Self{vocab,ids,merges,bytes,inverse,special,bos,eos,add_bos,split_digits})
    }
    // Restricted ASCII GPT-2 pretokenization: letters, digits, punctuation, spaces,
    // contractions; reject non-ASCII and non-space whitespace rather than silently
    // using different Unicode category semantics. No special-token parsing.
    pub fn encode(&self,text:&str)->io::Result<Vec<u32>>{
        if text.len()>16384||!text.bytes().all(|b|b==b' '||b.is_ascii_graphic()){return Err(invalid("reference tokenizer supports bounded printable ASCII only"));}
        let mut out=Vec::new();if self.add_bos{out.push(self.bos.ok_or_else(||invalid("missing BOS"))?);}
        let b=text.as_bytes();let mut i=0;
        fn category(b:u8)->u8{if b.is_ascii_alphabetic(){1}else if b.is_ascii_digit(){2}else if b==b' '{0}else{3}}
        while i<b.len(){
            let start=i;
            let contraction=["'s","'t","'re","'ve","'m","'ll","'d"].iter().find(|s|text[i..].starts_with(**s));
            if self.split_digits&&b[i].is_ascii_digit(){i+=1;}
            else if let Some(s)=contraction{i+=s.len();}
            else if b[i]==b' '{
                while i<b.len()&&b[i]==b' '{i+=1;}
                if i<b.len()&&!(self.split_digits&&b[i].is_ascii_digit()){if i-start>1{i-=1;}else{let c=category(b[i]);while i<b.len()&&category(b[i])==c{i+=1;}}}
            }else{
                let c=category(b[i]);i+=1;while i<b.len()&&category(b[i])==c{i+=1;}
            }
            if i-start>1024{return Err(invalid("pretoken length limit"));}
            let mut ids:Vec<u32>=b[start..i].iter().map(|&x|self.ids[&self.bytes[x as usize].to_string()]).collect();
            while let Some((_,pair))=ids.windows(2).filter_map(|w|self.merges.get(&(w[0],w[1])).map(|(r,_)|(*r,(w[0],w[1])))).min(){
                let z=self.merges[&pair].1;let mut next=Vec::with_capacity(ids.len());let mut j=0;
                while j<ids.len(){if j+1<ids.len()&&(ids[j],ids[j+1])==pair{next.push(z);j+=2;}else{next.push(ids[j]);j+=1;}}
                ids=next;
            }
            out.extend(ids);
        }
        Ok(out)
    }
    pub fn decode(&self,tokens:&[u32])->io::Result<Vec<u8>>{
        if tokens.len()>32768{return Err(invalid("token count limit"));}
        let mut out=Vec::new();
        for &id in tokens{
            let s=self.vocab.get(id as usize).ok_or_else(||invalid("token outside vocabulary"))?;
            if self.special.contains(&id){continue;}
            for c in s.chars(){
                out.push(*self.inverse.get(&c).ok_or_else(||invalid("invalid byte token"))?);
                if out.len()>4*1024*1024{return Err(invalid("decoded text limit"));}
            }
        }
        Ok(out)
    }
}
#[cfg(test)]
mod tests{
    use super::*;
    use std::collections::BTreeMap;
    #[test]fn byte_alphabet_roundtrip(){
        let a=alphabet();assert_eq!(a[32],'Ġ');assert_eq!(a[10],'Ċ');
        assert_eq!(a.iter().collect::<HashSet<_>>().len(),256);
        let mut tokens:Vec<String>=a.iter().map(|c|c.to_string()).collect();
        tokens.push("he".into());tokens.push("hel".into());tokens.push("12".into());
        let meta=BTreeMap::from([
          ("tokenizer.ggml.model".into(),TokenizerValue::Text("gpt2".into())),
          ("tokenizer.ggml.pre".into(),TokenizerValue::Text("gpt-2".into())),
          ("tokenizer.ggml.token_type".into(),TokenizerValue::Integers(vec![1;tokens.len()])),
          ("tokenizer.ggml.tokens".into(),TokenizerValue::Strings(tokens)),
          ("tokenizer.ggml.merges".into(),TokenizerValue::Strings(vec!["h e".into(),"he l".into(),"1 2".into()]))
        ]);
        let d=Directory{tokenizer:meta,llama:BTreeMap::new(),architecture:None,alignment:32,data_start:0,metadata_count:0,tensors:vec![],file_size:0};
        let t=ByteBpe::from_directory(&d).unwrap();
        assert_eq!(t.encode("hello").unwrap(),vec![257,108,111]);
        for s in ["hello world","It's  42!","  test ","a123!"]{assert_eq!(t.decode(&t.encode(s).unwrap()).unwrap(),s.as_bytes());}
        assert_eq!(t.encode("12").unwrap(),vec![258]);
        let mut t=t;t.split_digits=true;
        assert_eq!(t.encode("12 34").unwrap(),vec![49,50,32,51,52]);
        assert!(t.encode("caffè").is_err());assert!(t.decode(&[9999]).is_err());
    }
}
