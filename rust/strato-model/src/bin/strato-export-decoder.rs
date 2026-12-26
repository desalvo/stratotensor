// SPDX-License-Identifier: EUPL-1.2
#![forbid(unsafe_code)]
use std::{env,fs::File,io::{self,BufReader,BufWriter,Write},process::ExitCode};
use strato_model::llama::{Storage,export_layout};
fn run()->io::Result<()>{
    let args:Vec<_>=env::args_os().skip(1).collect();
    let storage=match args.as_slice() {
        [_,_] => Storage::Fp32,
        [_,_,flag] if flag=="--packed" => Storage::Packed,
        [_,_,flag] if flag=="--packed-index" => Storage::PackedIndex,
        _ => return Err(io::Error::new(io::ErrorKind::InvalidInput,
            "Usage: strato-export-decoder FILE.gguf CONTEXT [--packed|--packed-index] > reference.bin")),
    };
    let context=args[1].to_str().and_then(|s|s.parse::<u32>().ok()).ok_or_else(||io::Error::new(io::ErrorKind::InvalidInput,"invalid context"))?;
    let f=File::open(&args[0])?;
    if !f.metadata()?.is_file(){return Err(io::Error::new(io::ErrorKind::InvalidInput,"not a regular file"));}
    let mut reader=BufReader::new(f);
    let d=strato_model::inspect(&mut reader)?;
    // Export uses absolute seeks. Avoid buffered read-ahead into neighboring
    // matrices when copying a short inline norm from the inspected file.
    let mut source=reader.into_inner();
    let stdout=io::stdout();let mut out=BufWriter::new(stdout.lock());
    let limit=if storage!=Storage::Fp32 && d.architecture.as_deref()==Some("qwen3") {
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
    let p=export_layout(&mut source,&d,context,limit,&mut out,storage)?;
    out.flush()?;
    eprintln!("reference export: shape={:?} tied={} weight_bytes={}",p.shape,p.tied,p.weight_bytes);
    Ok(())
}
fn main()->ExitCode{match run(){Ok(())=>ExitCode::SUCCESS,Err(e)=>{eprintln!("{e}");ExitCode::FAILURE}}}
