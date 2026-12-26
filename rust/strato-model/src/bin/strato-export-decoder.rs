// SPDX-License-Identifier: EUPL-1.2
#![forbid(unsafe_code)]
use std::{env,fs::File,io::{self,BufReader,BufWriter,Write},process::ExitCode};
fn run()->io::Result<()>{
    let args:Vec<_>=env::args_os().skip(1).collect();
    let packed=args.len()==3 && args[2]=="--packed";
    if args.len()!=2&&!packed{return Err(io::Error::new(io::ErrorKind::InvalidInput,"Usage: strato-export-decoder FILE.gguf CONTEXT [--packed] > reference.bin"));}
    let context=args[1].to_str().and_then(|s|s.parse::<u32>().ok()).ok_or_else(||io::Error::new(io::ErrorKind::InvalidInput,"invalid context"))?;
    let f=File::open(&args[0])?;
    if !f.metadata()?.is_file(){return Err(io::Error::new(io::ErrorKind::InvalidInput,"not a regular file"));}
    let mut reader=BufReader::new(f);
    let d=strato_model::inspect(&mut reader)?;
    let stdout=io::stdout();let mut out=BufWriter::new(stdout.lock());
    let limit=if packed && d.architecture.as_deref()==Some("qwen3") {
        use strato_model::LlamaValue::U32;
        // The planner also validates every dimension and the full tensor set.
        let gib = match (d.llama.get("llama.embedding_length"),d.llama.get("llama.block_count")) {
            (Some(U32(4096)),Some(U32(36)))=>6u64,
            (Some(U32(5120)),Some(U32(40)))=>10,
            (Some(U32(5120)),Some(U32(64)))=>22,
            _=>3,
        };
        gib << 30
    } else {1u64<<30};
    let p=strato_model::llama::export_storage(&mut reader,&d,context,limit,&mut out,packed)?;
    out.flush()?;
    eprintln!("reference export: shape={:?} tied={} weight_bytes={}",p.shape,p.tied,p.weight_bytes);
    Ok(())
}
fn main()->ExitCode{match run(){Ok(())=>ExitCode::SUCCESS,Err(e)=>{eprintln!("{e}");ExitCode::FAILURE}}}
