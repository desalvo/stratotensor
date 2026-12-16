// SPDX-License-Identifier: EUPL-1.2
#![forbid(unsafe_code)]
use std::{env,fs::File,io::{self,BufReader,Read,Write},process::ExitCode};
use strato_model::{tokenizer::ByteBpe,chat::{parse_frame,MAX_CHAT_FRAME}};
fn bad(s:&'static str)->io::Error{io::Error::new(io::ErrorKind::InvalidInput,s)}
fn run()->io::Result<()>{
    let args:Vec<_>=env::args_os().skip(1).collect();
    if args.len()!=2{return Err(bad("Usage: strato-tokenize FILE.gguf encode|decode|info|chatml (text, IDs or STRCHAT1 via stdin)"));}
    let f=File::open(&args[0])?;
    if !f.metadata()?.is_file(){return Err(bad("not a regular model file"));}
    let d=strato_model::inspect(BufReader::new(f))?;
    let t=ByteBpe::from_directory(&d)?;
    if args[1]=="info" {
        let eos=t.eos.map(|x|x.to_string()).unwrap_or_else(||"null".into());
        println!("{{\"eos\":{eos},\"add_bos\":{}}}",t.add_bos);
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
