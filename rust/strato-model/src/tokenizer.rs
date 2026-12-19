// SPDX-License-Identifier: EUPL-1.2
//! Restricted byte-level BPE reference. No arbitrary model chat templates.
use std::{collections::{HashMap,HashSet},io};
use crate::{Directory,TokenizerValue,invalid,unicode_categories::category};
pub struct ByteBpe {
    vocab:Vec<String>, ids:HashMap<String,u32>, merges:HashMap<String,HashMap<String,usize>>,
    bytes:[char;256], inverse:HashMap<char,u8>, special:HashSet<u32>,
    pub bos:Option<u32>,pub eos:Option<u32>,pub add_bos:bool, split_digits:bool, qwen:bool,
    chatml:Option<(u32,u32)>,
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
// Split over scalar values, preserving exact UTF-8 byte boundaries and the
// optional literal ASCII-space prefix. SmolLM first isolates each N* scalar;
// that creates a segment boundary for preceding whitespace.
fn pretokens(text: &str, split_digits: bool) -> io::Result<Vec<&str>> {
    if text.len() > 16384 { return Err(invalid("prompt byte limit")); }
    let chars: Vec<(usize,char)> = text.char_indices().collect();
    let mut out = Vec::new();
    let mut i = 0;
    while i < chars.len() {
        let start = i;
        let c = category(chars[i].1);
        let contraction = ["'s","'t","'re","'ve","'m","'ll","'d"]
            .iter().find(|s| text[chars[i].0..].starts_with(**s));
        if split_digits && c == 2 {
            i += 1;
        } else if let Some(s) = contraction {
            i += s.len(); // contractions are ASCII
        } else if c == 0 {
            while i < chars.len() && category(chars[i].1) == 0 { i += 1; }
            if i < chars.len() && !(split_digits && category(chars[i].1) == 2) {
                if i - start > 1 {
                    // Greedy whitespace before nonspace leaves the last scalar.
                    i -= 1;
                } else if chars[start].1 == ' ' {
                    let next = category(chars[i].1);
                    while i < chars.len() && category(chars[i].1) == next { i += 1; }
                }
            }
        } else {
            i += 1;
            while i < chars.len() && category(chars[i].1) == c { i += 1; }
        }
        let lo = chars[start].0;
        let hi = chars.get(i).map_or(text.len(), |&(offset,_)| offset);
        if hi - lo > 1024 { return Err(invalid("pretoken length limit")); }
        out.push(&text[lo..hi]);
    }
    Ok(out)
}
// Qwen2 byte BPE boundaries, also used by dense Qwen3.
fn qwen_parts(text:&str)->io::Result<Vec<&str>>{
    if text.len()>16384{return Err(invalid("prompt byte limit"));}
    let chars:Vec<_>=text.char_indices().collect();
    let cat=|i:usize|chars.get(i).map(|p|category(p.1));
    let line=|i:usize|chars.get(i).is_some_and(|p|matches!(p.1,'\r'|'\n'));
    let mut parts=Vec::new();
    let mut i=0;
    while i<chars.len(){
        let start=chars[i].0;
        let bytes=&text.as_bytes()[start..];
        if let Some(c)=["'s","'t","'re","'ve","'m","'ll","'d"].iter().find(|c|
            bytes.get(..c.len()).is_some_and(|b|b.eq_ignore_ascii_case(c.as_bytes()))){
            i+=c.len();
        }else if cat(i)==Some(2){
            i+=1;
        }else if cat(i)==Some(1)||(!line(i)&&cat(i+1)==Some(1)){
            i+=1;
            while cat(i)==Some(1){i+=1;}
        }else if cat(i)==Some(3)||(chars[i].1==' '&&cat(i+1)==Some(3)){
            i+=1;
            while cat(i)==Some(3){i+=1;}
            while line(i){i+=1;}
        }else{
            let first=i;
            let mut last=None;
            while cat(i)==Some(0){
                if line(i){last=Some(i+1);}
                i+=1;
            }
            if let Some(end)=last{i=end;}
            else if i>first+1&&i<chars.len(){i-=1;}
            if first==i{return Err(invalid("invalid character class"));}
        }
        let end=chars.get(i).map_or(text.len(),|p|p.0);
        if end-start>1024{return Err(invalid("pretoken length limit"));}
        parts.push(&text[start..end]);
    }
    Ok(parts)
}

impl ByteBpe{
    pub fn from_directory(d:&Directory)->io::Result<Self>{
        let qwen=d.architecture.as_deref()==Some("qwen3")&&text(d,"tokenizer.ggml.pre")?=="qwen2";
        if text(d,"tokenizer.ggml.model")?!="gpt2"||!qwen&&!matches!(text(d,"tokenizer.ggml.pre")?,"gpt-2"|"smollm"){
            return Err(invalid("unsupported tokenizer/pretokenizer"));
        }
        let split_digits=qwen||text(d,"tokenizer.ggml.pre")?=="smollm";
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
        let bytes=alphabet();let inverse:HashMap<char,u8>=bytes.iter().enumerate().map(|(i,&c)|(c,i as u8)).collect();
        // Sparse BPE vocabularies need not contain every byte-alphabet symbol.
        // Resolve final pieces at encode time; never silently drop missing input.
        let mut merges:HashMap<String,HashMap<String,usize>>=HashMap::new();
        for (rank,m) in strings(d,"tokenizer.ggml.merges")?.iter().enumerate(){
            let (a,b)=m.split_once(' ').ok_or_else(||invalid("invalid BPE merge"))?;
            if a.is_empty()||b.is_empty()||a.len()+b.len()>4096||
                !a.chars().chain(b.chars()).all(|c|inverse.contains_key(&c)){
                return Err(invalid("invalid BPE merge symbols"));
            }
            if merges.entry(a.to_owned()).or_default().insert(b.to_owned(),rank).is_some(){
                return Err(invalid("duplicate BPE merge rule"));
            }
        }
        let id=|k:&str|->io::Result<Option<u32>>{match d.tokenizer.get(k){None=>Ok(None),Some(TokenizerValue::U32(v)) if (*v as usize)<vocab.len()=>Ok(Some(*v)),_=>Err(invalid("invalid special token ID"))}};
        let bos=id("tokenizer.ggml.bos_token_id")?;let eos=id("tokenizer.ggml.eos_token_id")?;
        let add_bos=matches!(d.tokenizer.get("tokenizer.ggml.add_bos_token"),Some(TokenizerValue::Bool(true)));
        if add_bos&&bos.is_none(){return Err(invalid("missing BOS"));}
        if matches!(d.tokenizer.get("tokenizer.ggml.add_eos_token"),Some(TokenizerValue::Bool(true))){return Err(invalid("automatic EOS unsupported"));}
        // Explicit SmolLM ChatML only: known family, distinct control/user-defined
        // markers and declared EOS matching the end-of-turn marker.
        let control_id=|s:&str| ids.get(s).copied().filter(|&id|matches!(types[id as usize],3|4));
        let chatml=match (control_id(crate::chat::START),control_id(crate::chat::END)) {
            (Some(start),Some(end)) if split_digits && start!=end && eos==Some(end)=>Some((start,end)),
            _=>None,
        };
        Ok(Self{vocab,ids,merges,bytes,inverse,special,bos,eos,add_bos,split_digits,qwen,chatml})
    }
    // Bounded UTF-8 GPT-2/SmolLM pretokenization using pinned UCD categories.
    // No special-token parsing, normalization or arbitrary chat templates.
    pub fn encode(&self,text:&str)->io::Result<Vec<u32>>{
        let mut out=Vec::new();if self.add_bos{out.push(self.bos.ok_or_else(||invalid("missing BOS"))?);}
        self.encode_plain(text,&mut out)?;
        Ok(out)
    }
    /// Insert control IDs directly instead of parsing reserved spellings in user text.
    pub fn encode_chatml(&self,messages:&[crate::chat::Message<'_>])->io::Result<Vec<u32>>{
        crate::chat::validate(messages)?;
        let (start,end)=self.chatml.ok_or_else(||invalid("unsupported SmolLM ChatML markers/EOS"))?;
        let mut out=Vec::new();
        if self.add_bos {out.push(self.bos.ok_or_else(||invalid("missing BOS"))?);}
        for m in messages{
            out.push(start);
            self.encode_plain(&format!("{}\n{}",m.role.as_str(),m.content),&mut out)?;
            out.push(end);
            self.encode_plain("\n",&mut out)?;
        }
        out.push(start);
        self.encode_plain("assistant\n",&mut out)?;
        if self.qwen{
            for marker in ["<think>","</think>"]{
                let id=*self.ids.get(marker).ok_or_else(||invalid("missing Qwen control token"))?;
                if !self.special.contains(&id){return Err(invalid("invalid Qwen control token"));}
                out.push(id);
                self.encode_plain("\n\n",&mut out)?;
            }
        }
        Ok(out)
    }
    fn encode_plain(&self,text:&str,out:&mut Vec<u32>)->io::Result<()> {
        let parts=if self.qwen{qwen_parts(text)?}else{pretokens(text,self.split_digits)?};
        for pretoken in parts {
            // Merge alphabet symbols, not token IDs: some merge intermediates
            // are absent from the model's final vocabulary.
            let mut pieces:Vec<String>=pretoken.as_bytes().iter().map(|&x|self.bytes[x as usize].to_string()).collect();
            while let Some((_,j))=pieces.windows(2).enumerate().filter_map(|(j,w)|
                self.merges.get(&w[0]).and_then(|next|next.get(&w[1])).map(|&rank|(rank,j))).min(){
                let right=pieces.remove(j+1);pieces[j].push_str(&right);
            }
            for piece in pieces{
                if let Some(&id)=self.ids.get(&piece).filter(|id|!self.special.contains(*id)){
                    out.push(id);
                }else{
                    // Lossless fallback for absent merged pieces. Refuse an
                    // unrepresentable byte instead of emitting a wrong ID.
                    for c in piece.chars(){
                        let id=self.ids.get(&c.to_string()).filter(|id|!self.special.contains(*id))
                            .ok_or_else(||io::Error::new(io::ErrorKind::InvalidData,format!("unrepresentable prompt byte 0x{:02x}",self.inverse[&c])))?;
                        out.push(*id);
                    }
                }
            }
        }
        Ok(())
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
    #[test]fn unicode_pretoken_boundaries(){
        assert_eq!(pretokens("Caffè  déjà\n世界! １２٣",false).unwrap(),
            ["Caffè"," "," déjà","\n","世界","!"," １２٣"]);
        assert_eq!(pretokens("Caffè  déjà\n世界! １２٣",true).unwrap(),
            ["Caffè"," "," déjà","\n","世界","!"," ","１","２","٣"]);
        assert_eq!(pretokens("e\u{301} Ⅷ² +🧪\t\nfoo",false).unwrap(),
            ["e","\u{301}"," Ⅷ²"," +🧪","\t","\n","foo"]);
        assert_eq!(pretokens("It's l'été  x\u{a0} ",true).unwrap(),
            ["It","'s"," l","'","été"," "," x","\u{a0} "]);
        assert_eq!(pretokens("a\t 12",true).unwrap(), ["a","\t ","1","2"]);
        assert_eq!(pretokens("",false).unwrap(), Vec::<&str>::new());
    }
    #[test]fn explicit_chatml_ids(){
        use crate::chat::{Message,Role};
        let mut tokens:Vec<String>=alphabet().iter().map(|c|c.to_string()).collect();
        tokens.extend([crate::chat::START.to_owned(),crate::chat::END.to_owned(),"<bos>".to_owned()]);
        let mut types=vec![1;256];types.extend([3,3,3]);
        let meta=BTreeMap::from([
          ("tokenizer.ggml.model".into(),TokenizerValue::Text("gpt2".into())),
          ("tokenizer.ggml.pre".into(),TokenizerValue::Text("smollm".into())),
          ("tokenizer.ggml.token_type".into(),TokenizerValue::Integers(types)),
          ("tokenizer.ggml.tokens".into(),TokenizerValue::Strings(tokens)),
          ("tokenizer.ggml.merges".into(),TokenizerValue::Strings(vec![])),
          ("tokenizer.ggml.bos_token_id".into(),TokenizerValue::U32(258)),
          ("tokenizer.ggml.eos_token_id".into(),TokenizerValue::U32(257)),
          ("tokenizer.ggml.add_bos_token".into(),TokenizerValue::Bool(true))
        ]);
        let mut d=Directory{tokenizer:meta,llama:BTreeMap::new(),architecture:None,alignment:32,data_start:0,metadata_count:0,tensors:vec![],file_size:0};
        let t=ByteBpe::from_directory(&d).unwrap();
        let m=[Message{role:Role::System,content:"rules"},Message{role:Role::User,content:"caffè"}];
        let mut expected=vec![258,256];
        expected.extend(b"system\nrules".iter().map(|&b|u32::from(b)));
        expected.extend([257,10,256]);
        expected.extend("user\ncaffè".bytes().map(u32::from));
        expected.extend([257,10,256]);expected.extend(b"assistant\n".iter().map(|&b|u32::from(b)));
        assert_eq!(t.encode_chatml(&m).unwrap(),expected);
        assert!(t.encode(crate::chat::START).unwrap().iter().all(|&id|id!=256));
        d.tokenizer.insert("tokenizer.ggml.eos_token_id".into(),TokenizerValue::U32(258));
        assert!(ByteBpe::from_directory(&d).unwrap().encode_chatml(&m).is_err());
    }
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
        // A sparse vocabulary can still encode all used printable bytes,
        // including a merge through an intermediate absent from the vocabulary.
        let mut sparse=d;
        if let Some(TokenizerValue::Strings(v))=sparse.tokenizer.get_mut("tokenizer.ggml.tokens"){
            v[0]="<unused-byte>".into();
            v[256]="<unused-intermediate>".into();
            v[63]="<missing-question>".into();
        }
        if let Some(TokenizerValue::Integers(v))=sparse.tokenizer.get_mut("tokenizer.ggml.token_type"){
            v[0]=3;v[256]=3;v[63]=3;
        }
        let sparse=ByteBpe::from_directory(&sparse).unwrap();
        assert_eq!(sparse.encode("hello").unwrap(),vec![257,108,111]);
        assert!(sparse.encode("?").is_err());
        for prompt in ["caffè e tè", "déjà vu", "東京 🧪", "e\u{301}", "１２٣ Ⅷ", "a\t b\r\n", "a\u{a0}b"] {
            assert_eq!(t.decode(&t.encode(prompt).unwrap()).unwrap(), prompt.as_bytes());
        }
        assert!(t.encode(&"é".repeat(513)).is_err());
        assert!(t.encode(&"a ".repeat(8193)).is_err());
        assert!(t.decode(&[9999]).is_err());
    }
}
