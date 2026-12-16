// SPDX-License-Identifier: EUPL-1.2
//! Bounded, explicit ChatML message framing. No model-supplied code execution.
use std::io;
use crate::invalid;

pub const MAX_CHAT_FRAME: usize = 16384 + 8 + 4 + 32 * 5;
pub const MAX_CHAT_BYTES: usize = 16384;
pub const MAX_MESSAGES: usize = 32;
pub const START: &str = "<|im_start|>";
pub const END: &str = "<|im_end|>";

#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Role { System, User, Assistant }
impl Role {
    pub fn as_str(self) -> &'static str {
        match self { Self::System => "system", Self::User => "user", Self::Assistant => "assistant" }
    }
    fn from_byte(b:u8) -> io::Result<Self> {
        match b { 0=>Ok(Self::System), 1=>Ok(Self::User), 2=>Ok(Self::Assistant),
            _=>Err(invalid("invalid chat role")) }
    }
}
#[derive(Clone,Copy,Debug)]
pub struct Message<'a> { pub role: Role, pub content: &'a str }

/// Require an explicit system turn, alternating users and assistants, and a
/// final user turn. Never insert an undocumented model-specific system prompt.
pub fn validate(messages: &[Message<'_>]) -> io::Result<()> {
    if messages.len()<2 || messages.len()>MAX_MESSAGES || messages.len()%2!=0 {
        return Err(invalid("chat requires system, alternating user/assistant, final user"));
    }
    let mut bytes=START.len()+"assistant\n".len();
    for (i,m) in messages.iter().enumerate() {
        let expected=if i==0 {Role::System} else if i%2==1 {Role::User} else {Role::Assistant};
        if m.role!=expected || m.content.is_empty() || m.content.contains(START) || m.content.contains(END) {
            return Err(invalid("invalid chat order, empty content or reserved marker"));
        }
        bytes=bytes.checked_add(START.len()+m.role.as_str().len()+1+END.len()+1)
            .and_then(|n|n.checked_add(m.content.len())).ok_or_else(||invalid("chat size overflow"))?;
        if bytes>MAX_CHAT_BYTES {return Err(invalid("rendered chat byte limit"));}
    }
    Ok(())
}
/// Wire: STRCHAT1, u32 little-endian count, repeated role byte, u32
/// little-endian UTF-8 byte length, bytes. Reject trailing data.
pub fn parse_frame(mut input: &[u8]) -> io::Result<Vec<Message<'_>>> {
    fn take<'a>(input: &mut &'a [u8], n:usize)->io::Result<&'a [u8]>{
        if n>input.len(){return Err(invalid("truncated chat frame"));}
        let (head,tail)=input.split_at(n);*input=tail;Ok(head)
    }
    fn count(input:&mut &[u8])->io::Result<usize>{
        Ok(u32::from_le_bytes(take(input,4)?.try_into().map_err(|_|invalid("chat length"))?) as usize)
    }
    if input.len()>MAX_CHAT_FRAME || take(&mut input,8)?!=b"STRCHAT1" {return Err(invalid("invalid chat frame"));}
    let n=count(&mut input)?;
    if !(2..=MAX_MESSAGES).contains(&n){return Err(invalid("chat count limit"));}
    let mut messages=Vec::with_capacity(n);
    for _ in 0..n {
        let role=Role::from_byte(take(&mut input,1)?[0])?;
        let size=count(&mut input)?;
        if size>MAX_CHAT_BYTES {return Err(invalid("chat content limit"));}
        let content=std::str::from_utf8(take(&mut input,size)?).map_err(|_|invalid("invalid chat UTF-8"))?;
        messages.push(Message{role,content});
    }
    if !input.is_empty(){return Err(invalid("trailing chat frame bytes"));}
    validate(&messages)?;
    Ok(messages)
}
#[cfg(test)]
mod tests{
    use super::*;
    #[test]fn frame_and_validation(){
        let mut f=b"STRCHAT1".to_vec();f.extend(2u32.to_le_bytes());
        for (r,c) in [(0u8,"Rules"),(1,"Caffè?")] {
            f.push(r);f.extend((c.len() as u32).to_le_bytes());f.extend(c.as_bytes());
        }
        let m=parse_frame(&f).unwrap();
        assert_eq!(m[1].role,Role::User);assert_eq!(m[1].content,"Caffè?");
        for n in 0..f.len(){assert!(parse_frame(&f[..n]).is_err());}
        let mut extra=f.clone();extra.push(0);assert!(parse_frame(&extra).is_err());
        let mut bad=f.clone();bad[12]=2;assert!(parse_frame(&bad).is_err());
        let mut bad_utf=f.clone();*bad_utf.last_mut().unwrap()=255;assert!(parse_frame(&bad_utf).is_err());
        let sys=Message{role:Role::System,content:"rules"};
        assert!(validate(&[sys,Message{role:Role::User,content:START}]).is_err());
        let long="a".repeat(MAX_CHAT_BYTES);
        assert!(validate(&[sys,Message{role:Role::User,content:&long}]).is_err());
        assert!(validate(&[sys,Message{role:Role::Assistant,content:"bad order"}]).is_err());
    }
}
