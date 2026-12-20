// SPDX-License-Identifier: EUPL-1.2
#![forbid(unsafe_code)]
use std::{env,fs::File,io::{self,BufRead,BufReader,Read,Write},process::ExitCode};
use strato_model::{tokenizer::ByteBpe,chat::{parse_frame,MAX_CHAT_FRAME}};
fn bad(s:&'static str)->io::Error{io::Error::new(io::ErrorKind::InvalidInput,s)}
// Raw bytes are length framed. Control IDs are handled by the same
// restricted ChatML parser as one-shot mode. No chat state survives a frame.
fn answer(t:&ByteBpe, op:&str, payload:&[u8])->io::Result<Vec<u8>>{
    if op=="chatml" {
        return Ok(format!("{{\"ids\":{:?}}}", t.encode_chatml(&parse_frame(payload)?)?).into_bytes());
    }
    let text=std::str::from_utf8(payload).map_err(|_|bad("invalid UTF8"))?;
    if op=="encode" {
        return Ok(format!("{{\"ids\":{:?}}}",t.encode(text)?).into_bytes());
    }
    if op!="decode" {return Err(bad("invalid operation"));}
    let ids=text.split_ascii_whitespace().map(|s|s.parse::<u32>().map_err(|_|bad("invalid ID")))
        .collect::<io::Result<Vec<_>>>()?;
    let mut result=b"{\"hex\":\"".to_vec();
    for b in t.decode(&ids)? {write!(result,"{b:02x}")?;}
    result.extend_from_slice(b"\"}");
    Ok(result)
}
fn serve(t:&ByteBpe)->io::Result<()>{
    let mut input=io::stdin().lock();
    let mut output=io::stdout().lock();
    writeln!(output,"{{\"protocol\":\"STBPE1\"}}")?;
    output.flush()?;
    loop {
        let mut line=String::new();
        if Read::take(&mut input,65).read_line(&mut line)?==0 {return Ok(());}
        let Some((op,size))=line.strip_suffix('\n').and_then(|s|s.split_once(' ')) else {
            return Err(bad("invalid header"));
        };
        let len=size.parse::<usize>().map_err(|_|bad("invalid size"))?;
        let limit=match op {"chatml"=>MAX_CHAT_FRAME,"encode"|"decode"=>262144,_=>return Err(bad("invalid operation"))};
        if len>limit {return Err(bad("oversized request"));}
        let mut payload=vec![0;len];
        input.read_exact(&mut payload)?;
        match answer(t,op,&payload){
            Ok(reply) if reply.len()<=8*1024*1024+64=>output.write_all(&reply)?,
            _=>output.write_all(b"{\"rejected\":true}")?,
        }
        output.write_all(b"\n")?;
        output.flush()?;
    }
}
fn run()->io::Result<()>{
    let args:Vec<_>=env::args_os().skip(1).collect();
    if args.len()!=2{return Err(bad("Usage: strato-tokenize FILE.gguf encode|decode|info|chatml|worker (text, IDs or STRCHAT1 via stdin)"));}
    let f=File::open(&args[0])?;
    if !f.metadata()?.is_file(){return Err(bad("not a regular model file"));}
    let d=strato_model::inspect(BufReader::new(f))?;
    let t=ByteBpe::from_directory(&d)?;
    drop(d);
    if args[1]=="worker" {return serve(&t);}
    if args[1]=="info" {
        let eos=t.eos.map(|x|x.to_string()).unwrap_or_else(||"null".into());
        println!("{{\"eos\":{eos},\"protocol\":\"STBPE1\",\"add_bos\":{}}}",t.add_bos);
        return Ok(());
    }
    if args[1]=="chatml" {
        let mut frame=Vec::new();
        io::stdin().take((MAX_CHAT_FRAME+1) as u64).read_to_end(&mut frame)?;
        let messages=parse_frame(&frame)?;
        let ids=t.encode_chatml(&messages)?;
        for (i,id) in ids.iter().enumerate(){if i>0{print!(" ");}print!("{id}");}
        println!();
        return Ok(());
    }
    let mut input=String::new();
    io::stdin().take(262145).read_to_string(&mut input)?;
    if input.len()>262144{return Err(bad("input exceeds limit"));}
    match args[1].to_str(){
        Some("encode")=>{
            let ids=t.encode(&input)?;
            for (i,id) in ids.iter().enumerate(){if i>0{print!(" ");}print!("{id}");}
            println!();
        },
        Some("decode")=>{
            let ids=input.split_ascii_whitespace().map(|s|s.parse::<u32>().map_err(|_|bad("invalid token ID"))).collect::<io::Result<Vec<_>>>()?;
            io::stdout().write_all(&t.decode(&ids)?)?;
        },
        _=>return Err(bad("unknown operation"))
    }
    Ok(())
}
fn main()->ExitCode{match run(){Ok(())=>ExitCode::SUCCESS,Err(e)=>{eprintln!("{e}");ExitCode::FAILURE}}}
